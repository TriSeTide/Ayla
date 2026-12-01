"""Account entry points. Passwords stay out of argv and command history."""

import getpass
import sys

from .transport import AylaError


def _password(args):
    if args.password_stdin:
        line = sys.stdin.readline()
        if not line:
            raise AylaError("标准输入缺少密码")
        return line.rstrip("\r\n")
    if not sys.stdin.isatty():
        raise AylaError("请在终端输入密码，或用 --password-stdin 从标准输入读取")
    return getpass.getpass("密码: ")


def _login(args, client):
    client.signin(
        "/auth/login/", {"username": args.username, "password": _password(args)}
    )
    return {"signed_in": args.username}


def _register(args, client):
    fields = {
        "username": args.username,
        "email": args.email,
        "code": args.code,
        "password": _password(args),
    }
    if args.nickname is not None:
        fields["nickname"] = args.nickname
    return client.signin("/auth/register/", fields)


def _logout(args, client):
    client.logout()
    return {"signed_out": True}


def _change_password(args, client):
    return client.request(
        "POST",
        "/auth/change-password/",
        json={"code": args.code, "new_password": _password(args)},
    )


def register(subparsers):
    group = subparsers.add_parser("auth", help="登录、注册、邮箱验证与凭据管理")
    actions = group.add_subparsers(dest="auth_command", required=True)

    def action(name, help_text, handler):
        parser = actions.add_parser(name, help=help_text, description=help_text)
        parser.set_defaults(run=handler)
        return parser

    def password_option(p):
        p.add_argument(
            "--password-stdin", action="store_true", help="从标准输入读取一行密码"
        )

    p = action("login", "登录并保存当前服务器的会话", _login)
    p.add_argument("username")
    password_option(p)
    p = action("register", "用邮箱验证码注册并登录", _register)
    p.add_argument("username")
    p.add_argument("email")
    p.add_argument("--code", required=True)
    p.add_argument("--nickname")
    password_option(p)
    p = action(
        "code",
        "发送邮箱验证码",
        lambda a, c: c.public(
            "POST", "/auth/send-email-code/", json={"email": a.email}
        ),
    )
    p.add_argument("email")
    p = action("change-password", "用邮箱验证码设置新密码", _change_password)
    p.add_argument("--code", required=True)
    password_option(p)
    p = action(
        "change-email",
        "使用验证码更换邮箱",
        lambda a, c: c.request(
            "POST",
            "/auth/change-email/",
            json={
                "new_email": a.email,
                "new_code": a.new_code,
                "current_code": a.current_code,
            },
        ),
    )
    p.add_argument("email")
    p.add_argument("--new-code", required=True)
    p.add_argument("--current-code", default="", help="已绑定旧邮箱时必填")
    action("logout", "清除当前服务器的本地登录凭据", _logout)
