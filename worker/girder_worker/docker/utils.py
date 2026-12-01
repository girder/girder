import os
import select
import shutil
import uuid

import docker
from docker.errors import DockerException
from girder_worker import logger


def select_loop(exit_condition=lambda: True, readers=None, writers=None):
    """
    Run a select loop for a set of readers and writers

    :param exit_condition: A function to evaluate to determine if the select
        loop should terminate if all pipes are empty.
    :type exit_condition: function
    :param readers: The list of ReaderStreamConnector's that will be added to the
        select call.
    :type readers: list
    :param writers: The list of WriteStreamConnector's that will be added to the
        select call.
    :type writers: list
    """
    BUF_LEN = 65536

    try:
        while True:
            # We evaluate this first so that we get one last iteration of
            # of the loop before breaking out of the loop.
            exit = exit_condition()

            open_writers = [writer for writer in writers if writer.fileno() is not None]

            # get ready pipes, timeout of 100 ms
            readable, writable, _ = select.select(readers, open_writers, (), 0.1)

            for ready in readable:
                read = ready.read(BUF_LEN)
                if read == 0:
                    readers.remove(ready)

            for ready in writable:
                # TODO for now it's OK for the input reads to block since
                # input generally happens first, but we should consider how to
                # support non-blocking stream inputs in the future.
                written = ready.write(BUF_LEN)
                if written == 0:
                    writers.remove(ready)

            need_opening = [writer for writer in writers if writer.fileno() is None]
            for connector in need_opening:
                connector.open()

            # all pipes empty?
            empty = (not readers or not readable) and (not writers or not writable)

            if (empty and exit):
                break

    finally:
        for stream in readers + writers:
            stream.close()


CONTAINER_PATH = '/mnt/girder_worker/data'

# The image used to fix permissions on temporary volumes when the worker user
# cannot delete files written by a container.  It only needs ``chmod``.
CLEANUP_IMAGE_ENV = 'GIRDER_WORKER_CLEANUP_IMAGE'
DEFAULT_CLEANUP_IMAGE = 'busybox:latest'


def chmod_writable(host_paths):
    """
    Since files written by docker containers are owned by root, we can't
    clean them up in the worker process since that typically doesn't run
    as root. So, we run a lightweight container to make the temp dir cleanable.

    The image can be set with the ``GIRDER_WORKER_CLEANUP_IMAGE`` environment
    variable; the default is ``busybox:latest``.
    """
    if not isinstance(host_paths, (list, tuple)):
        host_paths = (host_paths,)

    if 'DOCKER_CLIENT_TIMEOUT' in os.environ:
        timeout = int(os.environ['DOCKER_CLIENT_TIMEOUT'])
        client = docker.from_env(version='auto', timeout=timeout)
    else:
        client = docker.from_env(version='auto')

    config = {
        'tty': True,
        'volumes': {},
        'detach': False,
        'remove': True
    }

    container_paths = []
    for host_path in host_paths:
        container_path = os.path.join(CONTAINER_PATH, uuid.uuid4().hex)
        container_paths.append(container_path)
        config['volumes'][host_path] = {
            'bind': container_path,
            'mode': 'rw'
        }

    # X (not x) keeps files non-executable but makes every directory
    # traversable, which deleting its entries requires.
    args = ['chmod', '-R', 'a+rwX'] + container_paths
    image = os.environ.get(CLEANUP_IMAGE_ENV) or DEFAULT_CLEANUP_IMAGE

    try:
        client.containers.run(image, args, **config)
    except DockerException:
        logger.exception('Error setting perms on docker volumes %s.' % host_paths)
        raise


def remove_temp_volume(host_path):
    """
    Remove a temporary volume.

    The volume is first removed directly.  Only if that leaves something
    behind (typically directories created by root inside the container) is a
    helper container used to fix permissions, after which the removal is
    retried.  Nothing here raises: if the volume cannot be removed it is
    logged and False is returned so the caller can try again later.

    :param host_path: The host path of the temporary volume.
    :type host_path: str
    :returns: True if the volume is gone.
    :rtype: bool
    """
    if os.path.lexists(host_path):
        shutil.rmtree(host_path, ignore_errors=True)
    if os.path.lexists(host_path):
        try:
            chmod_writable(host_path)
        except Exception:
            # chmod_writable already logged the docker exception
            pass
        shutil.rmtree(host_path, ignore_errors=True)
    if os.path.lexists(host_path):
        logger.warning(
            'Unable to remove temporary volume %s; it will be retried later.', host_path)
        return False
    return True
