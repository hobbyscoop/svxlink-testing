"""Exercise RF/EchoLink arbitration through real transmitted audio, offline."""
import configparser
import io
import os
from pathlib import Path
import tarfile
import time

import pytest

from environment import Environment


def priority_config(priorities, linked=False):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.optionxform = str
    cfg.read("configs/svxlink.conf")
    cfg["GLOBAL"].pop("CFG_DIR", None)
    logic = cfg["RepeaterLogic"]
    logic.pop("ECHOLINK_SAME_PRIORITY", None)
    logic.update({"MODULES": "ModuleEchoLink", "FX_GAIN_NORMAL": "-100",
                  "FX_GAIN_LOW": "-100"})
    logic.update({key: str(value) for key, value in priorities.items()})
    cfg["ModuleEchoLink"] = {
        "NAME": "EchoLink", "ID": "2", "TIMEOUT": "300",
        "SERVERS": "127.0.0.1", "CALLSIGN": "TEST-R", "PASSWORD": "offline",
        "SYSOPNAME": "Offline test", "LOCATION": "Offline test",
        "DESCRIPTION": "Offline test", "BIND_ADDR": "127.0.0.1",
        "ALLOW_IP": "127.0.0.2/32", "MAX_QSOS": "1", "MAX_CONNECTIONS": "1",
        "USE_GSM_ONLY": "1", "LOCAL_RGR_SOUND": "0", "REMOTE_RGR_SOUND": "0",
        "CHECK_NR_CONNECTS": "0,300,120", "MUTE_LOGIC_LINKING": "0",
    }
    if linked:
        cfg["GLOBAL"].update({"LOGICS": "RepeaterLogic,LinkedLogic", "LINKS": "TestLink"})
        cfg["LinkedLogic"] = {
            "TYPE": "Simplex", "RX": "LinkedRx", "TX": "NONE", "CALLSIGN": "NONE",
            "EVENT_HANDLER": "/usr/share/svxlink/events.tcl", "SHORT_IDENT_INTERVAL": "0",
            "LONG_IDENT_INTERVAL": "0", "FX_GAIN_NORMAL": "-100", "FX_GAIN_LOW": "-100",
        }
        cfg["LinkedRx"] = {
            "TYPE": "LocalSim", "SIM_WAVEFORM": "SIN", "SIM_TONE_FQ": "900",
            "SIM_TONE_PWR": "0", "SIGLEV_DET": "SIM", "SIGLEV_DEFAULT": "100",
            "SQL_DET": "PTY", "PTY_PATH": "/tmp/linked-sql",
        }
        cfg["TestLink"] = {"CONNECT_LOGICS": "RepeaterLogic,LinkedLogic", "DEFAULT_ACTIVE": "1"}
    return cfg


@pytest.fixture
def priority_env(tmp_path, monkeypatch):
    def start(priorities, linked=False):
        cfg = priority_config(priorities, linked)
        config_path = tmp_path / "svxlink.conf"
        with config_path.open("w") as output:
            cfg.write(output, space_around_delimiters=False)
        monkeypatch.setenv("SVXLINK_CONFIG", str(config_path))
        env = Environment()
        try:
            assert env.start(), "SvxLink/remotes failed to start"
            peer = Path("tests/echolink_peer.py").read_bytes()
            archive = io.BytesIO()
            with tarfile.open(fileobj=archive, mode="w") as tar:
                item = tarfile.TarInfo("echolink_peer.py")
                item.size = len(peer)
                tar.addfile(item, io.BytesIO(peer))
            env.containers["svxlink"].put_archive("/tmp", archive.getvalue())
            env.containers["svxlink"].exec_run(
                ["sh", "-c", "python3 /tmp/echolink_peer.py > /tmp/peer.log 2>&1"],
                detach=True,
            )
            assert env.wait_for_find_in_logs(
                "svxlink", "TEST-L: EchoLink QSO state changed to CONNECTED", 10
            ), "Offline EchoLink peer failed to connect"
        except BaseException:
            if "svxlink" in env.containers:
                print(env.containers["svxlink"].logs().decode())
                print(env.containers["svxlink"].exec_run(["cat", "/tmp/peer.log"]).output.decode())
            env.stop()
            raise
        return env

    active = []

    def factory(priorities, linked=False):
        env = start(priorities, linked)
        active.append(env)
        return env

    yield factory
    for env in active:
        print(env.containers["svxlink"].logs().decode())
        env.stop()


def set_source(env, source, active):
    if source == "rf":
        env.open_squelch("remote1", active)
    else:
        command = (f"echo {'O' if active else 'Z'} > /tmp/linked-sql"
                   if source == "linked" else
                   f"echo {'on' if active else 'off'} > /tmp/echolink-tone")
        result = env.containers["svxlink"].exec_run(["sh", "-c", command])
        assert result.exit_code == 0


def assert_audio(env, source):
    """Require fresh tone measurements, then sustained audio of the winner."""
    remote = {"rf": "remote1", "echolink": "remote2", "linked": "linked"}[source]
    expected = {"rf": "300", "echolink": "600", "linked": "900"}[source]
    # Allow decoder/selector/TX buffers to settle, without accepting stale samples.
    assert env.wait_for_remote_by_tone(remote, 5), f"No {source} audio"
    time.sleep(0.3)
    start = len(Path("audio").read_bytes())
    time.sleep(0.6)
    samples = Path("audio").read_bytes()[start:].decode().splitlines()
    assert len(samples) >= 3, "No fresh transmitted audio measurements"
    assert all(sample == expected for sample in samples), (source, samples)


def require_patch(priorities):
    defaults = {"TX_AUDIO_PRIO_RX": 20, "TX_AUDIO_PRIO_LOGIC_CON": 10,
                "TX_AUDIO_PRIO_MODULE": 0}
    if os.environ.get("BRANCH", "priority") == "master" and any(
        value != defaults[key] for key, value in priorities.items()
    ):
        pytest.skip("Custom priorities require the #565 patch")


@pytest.mark.parametrize("first", ["rf", "echolink"])
@pytest.mark.parametrize("priorities,winner", [
    pytest.param({}, "rf", id="defaults"),
    pytest.param({"TX_AUDIO_PRIO_RX": 20, "TX_AUDIO_PRIO_MODULE": 0}, "rf",
                 id="explicit-defaults"),
    pytest.param({"TX_AUDIO_PRIO_MODULE": 20}, "first", id="equal-priority"),
    pytest.param({"TX_AUDIO_PRIO_MODULE": 30}, "echolink", id="module-higher"),
    pytest.param({"TX_AUDIO_PRIO_RX": -1}, "echolink", id="rx-lower"),
    pytest.param({"TX_AUDIO_PRIO_RX": -5, "TX_AUDIO_PRIO_MODULE": -5}, "first",
                 id="equal-negative"),
])
def test_rf_echolink_priority(priority_env, priorities, winner, first):
    require_patch(priorities)
    env = priority_env(priorities)
    second = "echolink" if first == "rf" else "rf"
    set_source(env, first, True)
    assert_audio(env, first)
    set_source(env, second, True)
    selected = first if winner == "first" else winner
    assert_audio(env, selected)
    # Stopping the winner must release the other continuously active source.
    set_source(env, selected, False)
    remaining = "echolink" if selected == "rf" else "rf"
    assert_audio(env, remaining)


@pytest.mark.skipif(os.environ.get("BRANCH", "priority") != "priority",
                    reason="Unpatched upstream ignores the new configuration")
@pytest.mark.parametrize("key", ["TX_AUDIO_PRIO_RX", "TX_AUDIO_PRIO_LOGIC_CON",
                                 "TX_AUDIO_PRIO_MODULE"])
@pytest.mark.parametrize("value", ["not-an-integer", "20oops", "2147483648"])
def test_invalid_priority_rejected(tmp_path, key, value):
    import docker

    cfg = priority_config({key: value})
    path = tmp_path / "invalid.conf"
    with path.open("w") as output:
        cfg.write(output, space_around_delimiters=False)
    client = docker.from_env()
    container = client.containers.run(
        "svxlink:priority", ["svxlink", "--config", "/invalid.conf"],
        volumes={str(path): {"bind": "/invalid.conf", "mode": "ro"}},
        detach=True,
    )
    try:
        status = container.wait(timeout=10)
        logs = container.logs().decode()
        assert status["StatusCode"] != 0, logs
        assert f"Illegal value for configuration variable RepeaterLogic/{key}" in logs
    finally:
        container.remove(force=True)
        client.close()


@pytest.mark.parametrize("linked_first", [True, False], ids=["linked-first", "other-first"])
@pytest.mark.parametrize("priorities,other,winner", [
    pytest.param({}, "rf", "rf", id="default-below-rf"),
    pytest.param({}, "echolink", "linked", id="default-above-module"),
    pytest.param({"TX_AUDIO_PRIO_LOGIC_CON": 30}, "rf", "linked", id="link-above-rf"),
    pytest.param({"TX_AUDIO_PRIO_LOGIC_CON": -1}, "echolink", "echolink", id="link-below-module"),
    pytest.param({"TX_AUDIO_PRIO_LOGIC_CON": 20}, "rf", "first", id="link-equal-rf"),
])
def test_linked_logic_priority(priority_env, priorities, other, winner, linked_first):
    require_patch(priorities)
    env = priority_env(priorities, linked=True)
    first, second = ("linked", other) if linked_first else (other, "linked")
    set_source(env, first, True)
    assert_audio(env, first)
    set_source(env, second, True)
    selected = first if winner == "first" else winner
    assert_audio(env, selected)
    set_source(env, selected, False)
    assert_audio(env, second if selected == first else first)
