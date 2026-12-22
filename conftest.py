import os
import shutil
import textwrap

import pytest

# Hosts a test may connect to under --offline-only. All are local:
# - localhost / 127.0.0.1 / 127.0.1: in-process apps and the gunicorn test.
# - 0.0.0.0: LocalTestServer and LocalTestServerSSL bind and are reached there.
# - 10.253.155.219: when serving on 0.0.0.0, werkzeug's get_interface_ip connects a
#   UDP socket to this address (no packet is sent) to find the LAN address it
#   prints; blocking it stops LocalTestServerSSL from starting.
OFFLINE_ALLOWED_HOSTS = "localhost,127.0.0.1,127.0.1,0.0.0.0,10.253.155.219"


def pytest_addoption(parser):
    group = parser.getgroup("pydap")
    group.addoption(
        "--offline-only",
        action="store_true",
        help="run only tests not marked `network`, with non-local sockets blocked",
    )
    group.addoption(
        "--network-only",
        action="store_true",
        help="run only tests marked `network`",
    )


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    offline = config.getoption("--offline-only")
    if offline and config.getoption("--network-only"):
        raise pytest.UsageError("--offline-only and --network-only cannot be combined")
    if offline:
        if not config.pluginmanager.hasplugin("socket"):
            raise pytest.UsageError("--offline-only needs pytest-socket installed")
        # Read by pytest-socket in its own pytest_configure, which runs after this.
        config.option.disable_socket = True
        config.option.allow_hosts = OFFLINE_ALLOWED_HOSTS


def pytest_itemcollected(item):
    # Every test without `network` is `offline`, so `-m offline` selects them.
    # Added here, before `-m` filtering runs.
    if item.get_closest_marker("network") is None:
        item.add_marker(pytest.mark.offline)


def pytest_collection_modifyitems(config, items):
    offline = config.getoption("--offline-only")
    if not (offline or config.getoption("--network-only")):
        return
    keep, drop = [], []
    for item in items:
        is_network = item.get_closest_marker("network") is not None
        (drop if is_network == offline else keep).append(item)
    if drop:
        config.hook.pytest_deselected(items=drop)
        items[:] = keep


@pytest.fixture(scope="session", autouse=True)
def set_local_env():
    os.environ["LOCAL_DEV"] = "1"


# Define which file to ignore in tests:
collect_ignore = ["setup.py", "bootstrap.py", "docs/conf.py"]

# This line should be deleted once the online documentation is
# fixed:
collect_ignore.append("docs/client.rst")

# These lines should be deleted when all examples use local files:
collect_ignore.append("docs/index.rst")
collect_ignore.append("src/pydap/client.py")

# LocalTestServerSSL is to be deprecated; its doctest fails intermittently under
# pytest-xdist. The module stays importable; only its doctest is not collected.
collect_ignore.append("src/pydap/server/devel_ssl.py")


@pytest.fixture
def cache_tmp_dir(tmp_path):
    """
    Per-test temp directory for on-disk caches (sqlite/filesystem).
    Each test gets its own path; pytest cleans tmp_path automatically.
    """
    d = tmp_path / "requests-cache"
    d.mkdir(parents=True, exist_ok=True)
    yield d
    # Best-effort cleanup of WAL/SHM etc. (pytest will remove tmp_path anyway)
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture()
def dmrpp_xml_with_missing_attrib():
    """Return a DMR++ XML string with missing attributes for validation testing."""
    return textwrap.dedent("""\
        <?xml version="1.0" encoding="ISO-8859-1"?>
        <Dataset xmlns="http://xml.opendap.org/ns/DAP/4.0#"
        xmlns:dmrpp="http://xml.opendap.org/dap/dmrpp/1.0.0#"
        dapVersion="4.0" dmrVersion="1.0" name="validation_test.nc"
        dmrpp:href="OPeNDAP_DMRpp_DATA_ACCESS_URL" dmrpp:version="3.21.1-451">
            <Dimension size="10"/>
            <Float32 name="data">
                <Dim size="10"/>
                <Attribute name="long_name" type="String">
                    <Value>Test Data</Value>
                </Attribute>
                <dmrpp:chunks fillValue="0" byteOrder="LE">
                    <dmrpp:chunkDimensionSizes>10</dmrpp:chunkDimensionSizes>
                    <dmrpp:chunk offset="100" nBytes="400"/>
                </dmrpp:chunks>
            </Float32>
        </Dataset>
        """)
