import asyncio

import pytest

from mcp_mikrotik.scope.system import backup as mod


def _run(coro):
    return asyncio.run(coro)


SAMPLE_FILES = (
    "Flags: S - shared\n"
    ' 0   .id=*1 name="flash/backup.backup" type="backup" size=102400 '
    'creation-time=2026-01-01 00:00:00 last-modified=2026-01-01 00:00:00\n'
)


def _router(reply: str):
    seen = []
    devices = []

    async def execute(command, _ctx, device=None):
        seen.append(command)
        devices.append(device)
        return reply

    execute.seen = seen
    execute.devices = devices
    return execute


def test_list_files_success_excludes_contents(ctx, monkeypatch):
    execute = _router(SAMPLE_FILES)
    monkeypatch.setattr(mod, "execute_mikrotik_command", execute, raising=True)

    out = _run(mod.mikrotik_list_files(ctx, device="edge"))

    assert execute.devices == ["edge"]
    assert execute.seen == [
        "/file print detail proplist=.id,name,type,size,creation-time,last-modified"
    ]
    assert "contents" not in mod._FILE_PROPLIST.split(",")
    assert out.startswith("FILES:\n\n")
    assert "flash/backup.backup" in out


def test_list_files_filters_and_quotes_special_chars(ctx, monkeypatch):
    execute = _router(SAMPLE_FILES)
    monkeypatch.setattr(mod, "execute_mikrotik_command", execute, raising=True)

    _run(
        mod.mikrotik_list_files(
            ctx,
            name_filter='a"b$c\\d',
            file_type='type"1',
        )
    )

    assert execute.seen == [
        "/file print detail proplist=.id,name,type,size,creation-time,last-modified "
        'where name~"a\\"b\\$c\\\\d" and type="type\\"1"'
    ]


@pytest.mark.parametrize(
    "reply",
    [
        "",
        "   \n",
        "Flags: S - shared\n",
        "Flags: S - shared\n       ",
    ],
)
def test_list_files_empty_or_legend_only(reply, ctx, monkeypatch):
    execute = _router(reply)
    monkeypatch.setattr(mod, "execute_mikrotik_command", execute, raising=True)

    out = _run(mod.mikrotik_list_files(ctx, name_filter="missing"))

    assert out == "No files found matching the criteria."
