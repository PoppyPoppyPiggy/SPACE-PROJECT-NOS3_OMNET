"""Slow test group. The default run (`python3 -m pytest -q`) leaves this group out (addopts in pytest.ini).
These tests actually run the simulation or start a process and wait. To run them alone: `python3 -m pytest -q -m slow`,
to run everything: `python3 -m pytest -q -m "slow or not slow"`."""
import pytest

SLOW = (
    "tests/space/test_space_link.py",              # runs the orbit and link simulation inside INET
    "tests/realtime/test_realtime_scheduler.py",   # runs a simulation that lags behind the wall clock
    "tests/visual/test_drop_filter.py",            # compiles and runs the Qtenv filter
    "tests/nos3/test_nos3_relay.py",               # starts the relay process and waits for it to end
    "tests/pcap/test_console_launcher.py",         # actually starts and stops the console
    "tests/ivv/test_ivv_run.py::test_real_run_children_do_not_get_the_terminals_group_signal",
    "tests/ivv/test_ivv_run.py::test_real_run_times_out_and_tolerates_bad_bytes",
    "tests/live/test_node_banner.py::test_no_node_is_handed_a_connection_the_policy_blocks",
    "tests/pcap/test_console_server.py::test_banner_commands_carry_no_flow_codes_on_screen",
)


@pytest.hookimpl(tryfirst=True)   # added before the step that selects by marker
def pytest_collection_modifyitems(config, items):
    for item in items:
        if item.nodeid.startswith(SLOW):
            item.add_marker(pytest.mark.slow)
