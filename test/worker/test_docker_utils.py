import os
import shutil
from unittest import mock

import pytest
from girder_worker.docker.utils import chmod_writable, remove_temp_volume


@pytest.fixture
def docker_client():
    with mock.patch('girder_worker.docker.utils.docker.from_env') as from_env:
        yield from_env.return_value


def test_chmod_writable_uses_traversable_dirs_and_default_image(docker_client):
    chmod_writable('/host/path')
    (image, args), kwargs = docker_client.containers.run.call_args
    assert image == 'busybox:latest'
    # 'X' adds execute to directories only, which is needed to delete their contents
    assert args[:3] == ['chmod', '-R', 'a+rwX']
    assert len(args) == 4
    assert kwargs['volumes'] == {'/host/path': {'bind': args[3], 'mode': 'rw'}}
    assert kwargs['remove'] is True


def test_chmod_writable_image_from_environment(docker_client):
    with mock.patch.dict(os.environ, {'GIRDER_WORKER_CLEANUP_IMAGE': 'my/chmod:1'}):
        chmod_writable(['/a', '/b'])
    (image, args), kwargs = docker_client.containers.run.call_args
    assert image == 'my/chmod:1'
    assert set(kwargs['volumes'].keys()) == {'/a', '/b'}


def _make_volume(root, name='tmpvolume'):
    host_path = os.path.join(root, name)
    os.mkdir(host_path)
    with open(os.path.join(host_path, 'output.txt'), 'w') as fh:
        fh.write('data')
    return host_path


def test_remove_temp_volume_without_helper_container(tmp_path):
    host_path = _make_volume(str(tmp_path))
    with mock.patch('girder_worker.docker.utils.chmod_writable') as chmod:
        assert remove_temp_volume(host_path) is True
    # A directory the worker can delete itself must not need a container
    chmod.assert_not_called()
    assert not os.path.exists(host_path)


def test_remove_temp_volume_uses_helper_when_needed(tmp_path):
    host_path = _make_volume(str(tmp_path))
    real_rmtree = shutil.rmtree

    def stubborn_rmtree(path, ignore_errors=False):
        # Simulate root-owned contents: nothing is removed until chmod ran
        if chmod.called:
            real_rmtree(path, ignore_errors=ignore_errors)

    with mock.patch('girder_worker.docker.utils.chmod_writable') as chmod, \
            mock.patch('girder_worker.docker.utils.shutil.rmtree', side_effect=stubborn_rmtree):
        assert remove_temp_volume(host_path) is True
    chmod.assert_called_once_with(host_path)
    assert not os.path.exists(host_path)


def test_remove_temp_volume_failure_does_not_raise(tmp_path):
    host_path = _make_volume(str(tmp_path))
    with mock.patch('girder_worker.docker.utils.chmod_writable',
                    side_effect=Exception('no busybox')), \
            mock.patch('girder_worker.docker.utils.shutil.rmtree'):
        assert remove_temp_volume(host_path) is False
    assert os.path.isdir(host_path)


def test_remove_temp_volume_already_gone(tmp_path):
    assert remove_temp_volume(str(tmp_path / 'gone')) is True
