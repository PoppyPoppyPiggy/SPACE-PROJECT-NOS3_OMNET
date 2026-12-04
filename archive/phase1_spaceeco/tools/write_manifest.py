#!/usr/bin/env python3
"""Record inputs and installed toolchain identity for a simulation run."""
import argparse
import hashlib
import json
import os
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

INPUT_DIRECTORIES = ('ned', 'src', 'simulations', 'scripts', 'tools')
INPUT_SUFFIXES = ('.ned', '.cc', '.ini', '.xml', '.sh', '.py')
HASH_CHUNK_BYTES = 1024 * 1024


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(HASH_CHUNK_BYTES), b''):
            digest.update(chunk)
    return digest.hexdigest()


def model_inputs(root):
    """해시를 남길 모델 입력 파일. 빌드 산출물 폴더(src/out)는 뺀다."""
    files = []
    for directory in INPUT_DIRECTORIES:
        for path in (root / directory).rglob('*'):
            if (path.is_file() and path.suffix in INPUT_SUFFIXES
                    and 'out' not in path.relative_to(root).parts):
                files.append(path)
    return sorted(files)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--config', required=True)
    parser.add_argument('--ui', required=True)
    parser.add_argument('simulator_command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    omnet = Path(os.environ['SPACE_ECO_OMNET_ROOT'])
    inet = Path(os.environ['SPACE_ECO_INET_ROOT'])
    # run.sh는 '--' 뒤에 시뮬레이터 명령을 넘긴다. 구분자는 기록하지 않는다
    simulator_command = args.simulator_command
    if simulator_command[:1] == ['--']:
        simulator_command = simulator_command[1:]
    manifest = {
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'configuration': args.config, 'ui': args.ui,
        'default_run_number': 0, 'default_seed_set': 0,
        'simulator_command': simulator_command,
        'effective_settings_source': 'Run attributes and config entries in the .sca result file (CLI may override defaults).',
        'platform': platform.platform(), 'project': str(root),
        'omnetpp_root': str(omnet), 'omnetpp_version': (omnet / 'Version').read_text().strip(),
        'inet_root': str(inet),
        'inet_revision': subprocess.check_output(['git', '-C', str(inet), 'rev-parse', 'HEAD'], text=True).strip(),
        'inet_disabled_ned_packages': (inet / '.nedexclusions').read_text().splitlines(),
        'input_sha256': {str(p.relative_to(root)): sha256(p) for p in model_inputs(root)},
        'model_library_sha256': sha256(root / 'src/libSpaceEco.so'),
        'scope': 'Synthetic, static IPv4/UDP connectivity model; no physical telemetry, real build/test service, VLAN or firewall.',
    }
    (args.results / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')


if __name__ == '__main__':
    main()
