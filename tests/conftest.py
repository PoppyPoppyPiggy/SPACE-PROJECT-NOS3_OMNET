"""느린 시험 묶음. 기본 실행(`python3 -m pytest -q`)은 이 묶음을 빼고 돌린다(pytest.ini의 addopts).
시뮬레이션을 실제로 돌리거나 프로세스를 띄워 기다리는 시험이다. 따로 돌릴 때는 `python3 -m pytest -q -m slow`,
전부 돌릴 때는 `python3 -m pytest -q -m "slow or not slow"`."""
import pytest

SLOW = (
    "tests/space/test_space_link.py",              # INET 안에서 궤도·링크 시뮬레이션을 돌린다
    "tests/realtime/test_realtime_scheduler.py",   # 벽시계보다 뒤처진 시뮬레이션을 돌린다
    "tests/visual/test_drop_filter.py",            # Qtenv 필터를 컴파일해 돌린다
    "tests/nos3/test_nos3_relay.py",               # 중계 프로세스를 띄우고 끝나기를 기다린다
    "tests/pcap/test_console_launcher.py",         # 콘솔을 실제로 띄우고 내린다
    "tests/ivv/test_ivv_run.py::test_real_run_children_do_not_get_the_terminals_group_signal",
    "tests/ivv/test_ivv_run.py::test_real_run_times_out_and_tolerates_bad_bytes",
    "tests/live/test_node_banner.py::test_no_node_is_handed_a_connection_the_policy_blocks",
    "tests/pcap/test_console_server.py::test_banner_commands_carry_no_flow_codes_on_screen",
)


@pytest.hookimpl(tryfirst=True)   # 표시를 보고 고르는 단계보다 먼저 붙인다
def pytest_collection_modifyitems(config, items):
    for item in items:
        if item.nodeid.startswith(SLOW):
            item.add_marker(pytest.mark.slow)
