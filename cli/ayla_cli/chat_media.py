"""File and device media for Ayla's authorized signed-object protocol."""

import contextlib
import math
import mimetypes
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote, urlsplit, urlunsplit

import httpx

from .transport import AylaError

KINDS = ("image", "video", "voice", "file", "emoji")


def segment(value):
    """A single URL path component, never a path or URL."""
    value = str(value)
    if not value or value in (".", "..") or "/" in value or "\\" in value:
        raise ValueError("Invalid resource ID")
    return quote(value, safe="")


def _object_url(client, signed):
    """Like the web client, keep signed bytes and query but go through /minio."""
    if not signed or not isinstance(signed, str):
        raise ValueError("No signed object URL in server response")
    remote = urlsplit(signed)
    base = urlsplit(client.base_url)
    if remote.scheme not in ("https", "http") or not remote.netloc or not remote.path:
        raise ValueError("Server returned an invalid signed object URL")
    return urlunsplit(
        (
            base.scheme,
            base.netloc,
            base.path.rstrip("/") + "/minio" + remote.path,
            remote.query,
            "",
        )
    )


def _check_object(response):
    if not response.is_success:
        raise ValueError(f"Object transfer failed (HTTP {response.status_code})")


def _make_poster(client, media_id, path):
    if not shutil.which("ffmpeg"):
        print(
            "Video uploaded without optional poster (ffmpeg unavailable)",
            file=sys.stderr,
        )
        return None
    # JPEG bytes go to a private temporary file; avoid including a signed URL in argv.
    with tempfile.TemporaryDirectory() as temp:
        output = Path(temp, "frame.jpg")
        command = [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-ss",
            "0.1",
            "-i",
            str(path.absolute()),
            "-frames:v",
            "1",
            "-vf",
            "scale='min(640,iw)':-2",
            str(output),
        ]
        subprocess.run(command, check=True, timeout=30, capture_output=True)
        if not output.is_file() or output.stat().st_size > 2 * 1024 * 1024:
            raise ValueError("No suitable video poster was generated")
        return client.binary(
            "POST",
            f"/media/{segment(media_id)}:poster",
            data=output.read_bytes(),
            content_type="image/jpeg",
        )


def upload(client, path, kind=None, mime=None):
    path = Path(path).expanduser()
    if not path.is_file():
        raise ValueError("Choose a non-empty regular file")
    with path.open("rb") as source:
        size = os.fstat(source.fileno()).st_size
        if size <= 0:
            raise ValueError("Choose a non-empty regular file")
        mime = (
            (mime or mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            .split(";")[0]
            .strip()
        )
        if kind == "voice" and path.suffix.lower() == ".webm" and mime == "video/webm":
            mime = "audio/webm"
        if kind is None:
            family = mime.partition("/")[0]
            kind = family if family in ("image", "video") else "file"
        session = client.request(
            "POST",
            "/media/uploads",
            json={
                "kind": kind,
                "mime_type": mime,
                "expected_size": size,
            },
        )
        upload_id = segment(session["upload_id"])
        upload_path = f"/media/uploads/{upload_id}"
        try:
            if session.get("max_bytes") is not None and size > session["max_bytes"]:
                raise ValueError(
                    f"File exceeds server limit of {session['max_bytes']} bytes"
                )
            url = _object_url(client, session.get("presigned_url"))
            try:
                response = client.http.put(
                    url,
                    content=source,
                    headers={"Content-Type": mime, "Content-Length": str(size)},
                )
                if response.status_code == 404:
                    # A direct Django URL has no /minio reverse proxy. Reuse the owned
                    # upload session and rewind the file for the backend's streaming PUT.
                    source.seek(0)
                    response = client.http.put(
                        client.url(upload_path),
                        content=source,
                        headers={
                            "Authorization": "Bearer " + client.token(),
                            "Content-Type": mime,
                            "Content-Length": str(size),
                        },
                    )
                _check_object(response)
            except httpx.RequestError:
                raise ValueError(
                    "Object upload interrupted; check connectivity to the /minio proxy"
                ) from None
            result = client.request("POST", upload_path + ":complete")
        except (Exception, KeyboardInterrupt):
            try:
                client.request("DELETE", upload_path)
            except (AylaError, OSError, ValueError, httpx.HTTPError):
                print(
                    f"Could not cancel upload {upload_id}; it will expire",
                    file=sys.stderr,
                )
            raise
    if kind == "video":
        try:
            poster = _make_poster(client, result["media_id"], path)
            if poster:
                result["descriptor"].update(poster)
        except (OSError, ValueError, subprocess.SubprocessError, AylaError):
            print(
                "Video uploaded; optional video poster could not be published",
                file=sys.stderr,
            )
    return {**result, "upload_id": session["upload_id"]}


def _signed(client, media_id, variant):
    path = f"/media/{segment(media_id)}:sign"
    try:
        result = client.request(
            "POST", path, json={} if variant == "original" else {"variant": variant}
        )
    except AylaError as exc:
        if exc.status != 410 or variant != "original":
            raise
        # Expired image originals can still have a thumbnail. Report the actual variant.
        result = client.request("POST", path, json={"variant": "thumb"})
        variant = "thumb"
        print("Original expired; retrieving the remaining thumbnail", file=sys.stderr)
    return _object_url(client, result.get("url")), variant


@contextlib.contextmanager
def _new_output(destination):
    """Publish complete bytes atomically, without overwriting an existing file."""
    target = Path(destination).expanduser()
    if target.exists():
        raise ValueError(f"Destination already exists: {target}")
    with tempfile.NamedTemporaryFile(dir=target.parent) as temp:
        yield temp
        temp.flush()
        os.link(temp.name, target)


def download(client, media_id, destination, variant="original"):
    url, actual = _signed(client, media_id, variant)
    try:
        with contextlib.ExitStack() as stack:
            response = stack.enter_context(client.http.stream("GET", url))
            if response.status_code == 404:
                response.close()
                endpoint = {
                    "original": "content",
                    "thumb": "thumbnail",
                    "waveform": "waveform",
                }[actual]
                response = stack.enter_context(
                    client.http.stream(
                        "GET",
                        client.url(f"/media/{segment(media_id)}/{endpoint}"),
                        headers={"Authorization": "Bearer " + client.token()},
                    )
                )
            _check_object(response)
            with _new_output(destination) as out:
                size = 0
                for chunk in response.iter_bytes():
                    size += out.write(chunk)
    except httpx.RequestError:
        raise ValueError(
            "Object download interrupted; check connectivity to the /minio proxy"
        ) from None
    return {"path": str(destination), "size": size, "variant": actual}


def play(args, client):
    player = shutil.which(args.player)
    if not player:
        raise ValueError(f"Player executable unavailable: {args.player}")
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp, "media")
        download(client, args.media_id, path, args.variant)
        argv = [player]
        if Path(player).name == "ffplay":
            argv += ["-autoexit", "-loglevel", "error"]
        status = subprocess.run([*argv, str(path)], check=False).returncode
        if status:
            raise ValueError(f"Media player exited with status {status}")


def record(args, _client):
    if not shutil.which("ffmpeg"):
        raise ValueError("Install ffmpeg to record a voice message")
    if args.seconds is None and not sys.stdin.isatty():
        raise ValueError(
            "Provide --seconds when recording without an interactive terminal"
        )
    if args.seconds is not None and (
        args.seconds <= 0 or not math.isfinite(args.seconds)
    ):
        raise ValueError("Duration must be a positive finite number")
    with _new_output(args.output) as out:
        command = [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            args.input_format,
            "-i",
            args.device,
        ]
        if args.seconds is None:
            print("Recording. Press q to finish, Ctrl-C to discard.", file=sys.stderr)
        else:
            command.extend(["-nostdin", "-t", str(args.seconds)])
        command.extend(["-ac", "1", "-c:a", "libopus", "-f", "ogg", "pipe:1"])
        if subprocess.run(command, stdout=out, check=False).returncode:
            raise ValueError(
                "Recording failed. Check the audio device and ffmpeg input format"
            )
    return {"path": str(args.output), "mime_type": "audio/ogg"}


def register(subparsers):
    media = subparsers.add_parser(
        "media", help="Upload, download, play or record media"
    ).add_subparsers(required=True)
    upload_parser = media.add_parser(
        "upload", help="Upload a local file; return a reusable media ID"
    )
    upload_parser.add_argument("file", type=Path)
    upload_parser.add_argument("--kind", choices=KINDS)
    upload_parser.add_argument("--mime", help="Override file MIME type")
    upload_parser.set_defaults(run=lambda a, c: upload(c, a.file, a.kind, a.mime))
    for name, method in (("show", "GET"), ("delete", "DELETE")):
        parser = media.add_parser(
            name,
            help=(
                "Show media metadata" if method == "GET" else "Remove your unused media"
            ),
        )
        parser.add_argument("media_id")
        parser.set_defaults(
            run=lambda a, c, m=method: c.request(
                m, f"/media/{segment(a.media_id)}" + ("/" if m == "GET" else "")
            )
        )
    for name in ("download", "play"):
        parser = media.add_parser(
            name,
            help="Save to a new file"
            if name == "download"
            else "Open with a local media player",
        )
        parser.add_argument("media_id")
        parser.add_argument(
            "--variant", choices=("original", "thumb", "waveform"), default="original"
        )
        if name == "download":
            parser.add_argument("output", type=Path)
            parser.set_defaults(
                run=lambda a, c: download(c, a.media_id, a.output, a.variant)
            )
        else:
            parser.add_argument(
                "--player",
                default="ffplay",
                help="Executable accepting a local filename",
            )
            parser.set_defaults(run=play)
    parser = media.add_parser(
        "record", help="Record a Linux audio device to a new local Ogg/Opus file"
    )
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--seconds",
        type=float,
        help="Recording length. In a terminal, omit to stop with q",
    )
    parser.add_argument("--input-format", choices=("pulse", "alsa"), default="pulse")
    parser.add_argument("--device", default="default")
    parser.set_defaults(run=record)
