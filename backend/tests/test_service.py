"""Exercise installation and rollback only in a synthetic LaunchAgents tree."""

import plistlib

import pytest

from app import service


@pytest.fixture
def installation(monkeypatch, tmp_path):
    home = tmp_path / "Library/Application Support/FinoraService"
    home.mkdir(parents=True)
    monkeypatch.setattr(service, "HOME", home)
    monkeypatch.setattr(
        service, "AGENT", tmp_path / "LaunchAgents" / "local.finora.server.plist"
    )
    previous = home / "release-initial"
    previous.mkdir()
    service.write_agent(previous)
    return previous


def test_agent_definition_and_uninstall(installation, monkeypatch):
    agent = plistlib.loads(service.AGENT.read_bytes())
    assert agent["RunAtLoad"] and agent["KeepAlive"]["SuccessfulExit"] is False
    assert agent["ProgramArguments"][0] == str(
        installation / "backend/.venv/bin/python"
    )
    assert agent["WorkingDirectory"] == str(installation / "backend")
    assert service.installed() == installation
    monkeypatch.setattr(service, "job", lambda: "")
    service.manage("uninstall")
    assert not installation.exists() and not service.AGENT.exists()


def test_refuse_unrelated_job(installation):
    service.AGENT.write_bytes(
        service.definition(installation.parent.parent / "release-other")
    )
    with pytest.raises(RuntimeError, match="unrecognised"):
        service.manage("uninstall")
    assert installation.exists() and service.AGENT.exists()


@pytest.mark.parametrize("failure", ["stage", "start", None])
def test_deploy_switch_and_recovery(installation, monkeypatch, failure):
    calls = []

    def stage(path):
        calls.append("stage")
        if failure == "stage":
            raise RuntimeError("stage")

    def start():
        calls.append("start")
        if failure == "start" and service.installed() != installation:
            raise RuntimeError("start")

    monkeypatch.setattr(service, "job", lambda: "loaded")
    monkeypatch.setattr(service, "stage", stage)
    monkeypatch.setattr(service, "start", start)
    monkeypatch.setattr(service, "stop", lambda: calls.append("stop"))
    if failure:
        with pytest.raises(RuntimeError, match=failure):
            service.manage("update")
        assert service.installed() == installation and installation.exists()
        assert calls == (
            ["stage"]
            if failure == "stage"
            else ["stage", "stop", "start", "stop", "start"]
        )
    else:
        service.manage("update")
        assert not installation.exists()
        assert calls == ["stage", "stop", "start"]
    assert list(service.HOME.iterdir()) == [service.installed()]
