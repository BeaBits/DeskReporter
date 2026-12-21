import subprocess
import sys

import pytest

from deskreporter.single_instance import AlreadyRunning, InstanceLock


def test_second_instance_is_refused_until_first_releases(tmp_path):
    first = InstanceLock("reporter", tmp_path).acquire()
    with pytest.raises(AlreadyRunning):
        InstanceLock("reporter", tmp_path).acquire()
    first.release()
    InstanceLock("reporter", tmp_path).acquire().release()


def test_lock_is_held_against_another_process(tmp_path):
    code = (
        "import sys; from deskreporter.single_instance import InstanceLock, AlreadyRunning\n"
        "try:\n    InstanceLock('reporter', __import__('pathlib').Path(sys.argv[1])).acquire()\n"
        "except AlreadyRunning:\n    sys.exit(3)\n"
    )
    with InstanceLock("reporter", tmp_path):
        result = subprocess.run([sys.executable, "-c", code, str(tmp_path)],
                                env={"PYTHONPATH": "src"}, check=False)
        assert result.returncode == 3
    result = subprocess.run([sys.executable, "-c", code, str(tmp_path)], env={"PYTHONPATH": "src"}, check=False)
    assert result.returncode == 0


def test_lock_released_when_process_dies(tmp_path):
    code = (
        "import os, sys; from deskreporter.single_instance import InstanceLock\n"
        "InstanceLock('reporter', __import__('pathlib').Path(sys.argv[1])).acquire(); os._exit(1)\n"
    )
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], env={"PYTHONPATH": "src"}, check=False)
    InstanceLock("reporter", tmp_path).acquire().release()
