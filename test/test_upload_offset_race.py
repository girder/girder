import hashlib
import io
import os
import threading

import filelock
import pytest

from girder.exceptions import GirderException, ValidationException
from girder.models.file import File
from girder.models.folder import Folder
from girder.models.setting import Setting
from girder.models.upload import Upload
from girder.settings import SettingKey
from girder.utility import RequestBodyStream, filesystem_assetstore_adapter

CHUNK = 1024 * 1024


class StallingBody(io.BytesIO):
    """
    A request body that stops after ``at`` bytes until ``go`` is set, signalling
    ``stalled`` when it does. It mimics a chunk the server is still writing.
    """

    def __init__(self, data, at, stalled, go):
        super().__init__(data)
        self.at = at
        self.stalled = stalled
        self.go = go

    def read(self, size=-1):
        data = super().read(size)
        if self.tell() >= self.at and not self.stalled.is_set():
            self.stalled.set()
            self.go.wait(10)
        return data


def test_offset_requested_while_chunk_is_written(server, user, fsAssetstore, monkeypatch):
    """
    A client that dies after sending a chunk and resumes while the server is
    still writing it must end up with exactly the bytes it sent.

    Previously GET /file/offset measured the temp file mid-write without the
    chunk lock and saved that size as ``received``. The chunk then lost its
    conditional update and raised, leaving its bytes in the temp file, and the
    client appended a second copy of their tail at the offset it was given:
    the upload finalized at its declared size over a longer blob, with the
    wrong sha512.

    The chunk is held back from recording itself until the offset is given,
    so that the offset request, not the chunk, updates ``received``.
    """
    Setting().set(SettingKey.UPLOAD_MINIMUM_CHUNK_SIZE, 0)
    data = os.urandom(3 * CHUNK)
    folder = Folder().createFolder(user, 'uploads', parentType='user', creator=user)
    upload = Upload().createUpload(
        user=user, name='offset.bin', parentType='folder', parent=folder, size=len(data))
    Upload().handleChunk(upload, RequestBodyStream(io.BytesIO(data[:CHUNK]), size=CHUNK))

    adapter = filesystem_assetstore_adapter.FilesystemAssetstoreAdapter
    stalled = threading.Event()
    go = threading.Event()
    contended = threading.Event()
    answered = threading.Event()
    told = {}
    measure = adapter.requestOffset
    write = adapter.uploadChunk

    def requestOffset(self, upload):
        # Check that the chunk holds the lock this is about to wait for
        try:
            with filelock.FileLock(self._tempLockPath(upload), timeout=0):
                pass
        except filelock.Timeout:
            contended.set()
        return measure(self, upload)

    def uploadChunk(self, *args, **kwargs):
        upload = write(self, *args, **kwargs)
        answered.wait(10)
        return upload

    monkeypatch.setattr(adapter, 'requestOffset', requestOffset)
    monkeypatch.setattr(adapter, 'uploadChunk', uploadChunk)

    def landingChunk():
        body = StallingBody(data[CHUNK:2 * CHUNK], CHUNK // 2, stalled, go)
        # Its client is gone, so whatever this raises reaches nobody.
        try:
            Upload().handleChunk(
                Upload().load(upload['_id']), RequestBodyStream(body, size=CHUNK))
        except Exception:
            pass

    def resumingClient():
        resp = server.request(
            path='/file/offset', user=user, params={'uploadId': str(upload['_id'])})
        told['offset'] = resp.json['offset']
        answered.set()

    writer = threading.Thread(target=landingChunk)
    writer.start()
    assert stalled.wait(10), 'The chunk never started writing'
    asker = threading.Thread(target=resumingClient)
    asker.start()
    assert contended.wait(10), 'The offset was not requested while the chunk was written'
    go.set()
    writer.join(15)
    asker.join(15)
    assert not writer.is_alive() and not asker.is_alive()

    # The offset waited for the whole chunk, whose own update then lost, so
    # its bytes are left for the next chunk to hash.
    assert told['offset'] == 2 * CHUNK
    latest = Upload().load(upload['_id'])
    assert (latest['received'], latest['sha512received']) == (2 * CHUNK, CHUNK)

    offset = told['offset']
    while offset < len(data):
        piece = data[offset:offset + CHUNK]
        resp = server.request(
            path='/file/chunk', method='POST', user=user, body=piece,
            params={'uploadId': str(upload['_id']), 'offset': offset},
            type='application/octet-stream')
        assert resp.output_status.startswith(b'200'), resp.json
        offset += len(piece)

    assert resp.json['_modelType'] == 'file'
    file = File().load(resp.json['_id'], force=True)
    with File().open(file) as fh:
        assert fh.read() == data
    with open(File().getLocalFilePath(file), 'rb') as fh:
        assert len(fh.read()) == file['size']
    assert file['sha512'] == hashlib.sha512(data).hexdigest()


def _crashedUpload(user, data, recorded, written):
    """
    An upload whose server recorded ``recorded`` bytes of ``data`` but wrote
    ``written`` of them to the temp file before it died.
    """
    Setting().set(SettingKey.UPLOAD_MINIMUM_CHUNK_SIZE, 0)
    folder = Folder().createFolder(user, 'uploads', parentType='user', creator=user)
    upload = Upload().createUpload(
        user=user, name='crash.bin', parentType='folder', parent=folder, size=len(data))
    upload = Upload().handleChunk(
        upload, RequestBodyStream(io.BytesIO(data[:recorded]), size=recorded))
    with open(upload['tempFile'], 'ab') as fh:
        fh.write(data[recorded:written])
    return upload


def test_request_offset_does_not_modify_upload(user, fsAssetstore):
    data = os.urandom(3 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, 2 * CHUNK)
    before = dict(upload)
    assert Upload().requestOffset(upload) == 2 * CHUNK
    assert upload == before


def test_resume_after_server_died_mid_chunk(server, user, fsAssetstore):
    """
    Bytes the server wrote but never recorded are hashed by the next chunk.
    """
    data = os.urandom(3 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, CHUNK + CHUNK // 2)
    params = {'uploadId': str(upload['_id'])}
    offset = server.request(path='/file/offset', user=user, params=params).json['offset']
    assert offset == CHUNK + CHUNK // 2
    resp = server.request(
        path='/file/chunk', method='POST', user=user, body=data[offset:],
        params=dict(params, offset=offset), type='application/octet-stream')
    assert resp.output_status.startswith(b'200'), resp.json
    file = File().load(resp.json['_id'], force=True)
    with File().open(file) as fh:
        assert fh.read() == data
    assert file['sha512'] == hashlib.sha512(data).hexdigest()


def test_complete_after_server_died_on_last_chunk(server, user, fsAssetstore):
    """
    If the server wrote the whole last chunk but never recorded it, the
    client is told the upload is complete and finalizes it without sending
    another chunk; the checksum must still cover that chunk.
    """
    data = os.urandom(2 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, 2 * CHUNK)
    params = {'uploadId': str(upload['_id'])}
    offset = server.request(path='/file/offset', user=user, params=params).json['offset']
    assert offset == len(data)
    resp = server.request(path='/file/completion', method='POST', user=user, params=params)
    assert resp.output_status.startswith(b'200'), resp.json
    file = File().load(resp.json['_id'], force=True)
    with File().open(file) as fh:
        assert fh.read() == data
    assert file['sha512'] == hashlib.sha512(data).hexdigest()


def test_upload_started_before_sha512received(user, fsAssetstore):
    """
    An upload created before sha512received existed is still finalized with
    the right checksum.
    """
    data = os.urandom(2 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, CHUNK)
    Upload().update({'_id': upload['_id']}, {'$unset': {'sha512received': ''}})
    upload = Upload().load(upload['_id'])
    file = Upload().handleChunk(upload, RequestBodyStream(io.BytesIO(data[CHUNK:]), size=CHUNK))
    assert file['sha512'] == hashlib.sha512(data).hexdigest()


@pytest.mark.parametrize('chunks', [1, 2])
def test_offset_does_not_undo_a_later_chunk(server, user, fsAssetstore, monkeypatch, chunks):
    """
    A chunk recorded after GET /file/offset loaded the upload is not undone
    by it, and if that chunk finalized the upload, it is not brought back.
    """
    data = os.urandom(3 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, CHUNK)
    measure = Upload.requestOffset
    end = (1 + chunks) * CHUNK

    def requestOffset(self, upload):
        offset = measure(self, upload)
        Upload().handleChunk(
            Upload().load(upload['_id']),
            RequestBodyStream(io.BytesIO(data[CHUNK:end]), size=end - CHUNK))
        return offset

    monkeypatch.setattr(Upload, 'requestOffset', requestOffset)
    resp = server.request(path='/file/offset', user=user, params={'uploadId': str(upload['_id'])})
    assert resp.json == {'offset': CHUNK}
    latest = Upload().load(upload['_id'])
    if end < len(data):
        assert latest['received'] == end
    else:
        assert latest is None


def test_offset_gives_up_on_a_chunk_still_arriving(user, fsAssetstore, monkeypatch):
    data = os.urandom(2 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, CHUNK)
    monkeypatch.setattr(filesystem_assetstore_adapter, 'OFFSET_LOCK_TIMEOUT', 0.1)
    with filelock.FileLock(upload['tempFile'] + '.lock'):
        with pytest.raises(ValidationException, match='still being received'):
            Upload().requestOffset(upload)


def test_offset_of_a_finished_upload(user, fsAssetstore):
    """
    Asking for the offset of an upload that was canceled since it was loaded
    fails cleanly, without leaving its lock file behind.
    """
    data = os.urandom(2 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, CHUNK)
    Upload().cancelUpload(Upload().load(upload['_id']))
    with pytest.raises(ValidationException, match='no longer in progress'):
        Upload().requestOffset(upload)
    assert not os.path.exists(upload['tempFile'] + '.lock')


def test_offset_of_an_upload_without_its_temp_file(user, fsAssetstore):
    """
    An upload whose temp file was lost, e.g. with the temp directory, is not
    reported as finished: it still exists, but it cannot be resumed.
    """
    data = os.urandom(2 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, CHUNK)
    os.unlink(upload['tempFile'])
    with pytest.raises(GirderException, match='temp file of upload .* is missing'):
        Upload().requestOffset(upload)
    assert Upload().load(upload['_id']) is not None
    assert not os.path.exists(upload['tempFile'] + '.lock')


def test_finalize_refuses_a_short_temp_file(user, fsAssetstore):
    """
    If the temp file lost bytes that were reported by requestOffset but never
    hashed, the upload is not finalized with a checksum over fewer bytes.
    """
    data = os.urandom(2 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, 2 * CHUNK)
    upload['received'] = Upload().requestOffset(upload)
    with open(upload['tempFile'], 'r+b') as fh:
        fh.truncate(CHUNK + 10)
    with pytest.raises(GirderException, match='shorter than'):
        Upload().finalizeUpload(upload)


def test_empty_final_chunk_after_server_died_on_last_chunk(server, user, fsAssetstore):
    """
    The web client resumes by sending a chunk at the offset it was given, so
    when the server wrote the whole last chunk but never recorded it, the
    client sends an empty chunk at the end of the file. That must finalize
    the upload with a checksum that covers the unrecorded chunk.
    """
    data = os.urandom(2 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, 2 * CHUNK)
    params = {'uploadId': str(upload['_id'])}
    offset = server.request(path='/file/offset', user=user, params=params).json['offset']
    assert offset == len(data)
    resp = server.request(
        path='/file/chunk', method='POST', user=user, body=b'',
        params=dict(params, offset=offset), type='application/octet-stream')
    assert resp.output_status.startswith(b'200'), resp.json
    assert resp.json['_modelType'] == 'file'
    file = File().load(resp.json['_id'], force=True)
    with File().open(file) as fh:
        assert fh.read() == data
    assert file['sha512'] == hashlib.sha512(data).hexdigest()


def test_chunk_retried_at_an_old_offset_is_refused(server, user, fsAssetstore):
    """
    A chunk sent again for an offset the temp file has already grown past is
    refused before any of it is written, instead of being appended after the
    bytes it duplicates.
    """
    data = os.urandom(3 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, 2 * CHUNK)
    resp = server.request(
        path='/file/chunk', method='POST', user=user, body=data[CHUNK:2 * CHUNK],
        params={'uploadId': str(upload['_id']), 'offset': CHUNK},
        type='application/octet-stream')
    assert resp.output_status.startswith(b'400'), resp.json
    assert 'Request the offset' in resp.json['message']
    assert os.path.getsize(upload['tempFile']) == 2 * CHUNK
    assert Upload().load(upload['_id'])['received'] == CHUNK


def test_offset_of_a_temp_file_longer_than_the_upload(server, user, fsAssetstore):
    """
    If the temp file holds more bytes than the upload declared, the offset is
    refused and 'received' is left alone.
    """
    data = os.urandom(2 * CHUNK)
    upload = _crashedUpload(user, data, CHUNK, CHUNK)
    with open(upload['tempFile'], 'ab') as fh:
        fh.write(b'x' * (CHUNK + 1))
    resp = server.request(
        path='/file/offset', user=user, params={'uploadId': str(upload['_id'])})
    assert resp.output_status.startswith(b'400'), resp.json
    assert resp.json['message'] == 'Received too many bytes.'
    assert Upload().load(upload['_id'])['received'] == CHUNK


def test_chunks_for_a_temp_file_that_lost_bytes_are_refused(server, user, fsAssetstore):
    """
    If the temp file is shorter than 'received', the offset is not moved
    backwards, and no chunk is accepted, whether it is sent for the file's
    end or for 'received': either would be hashed or placed wrongly.
    """
    data = os.urandom(3 * CHUNK)
    upload = _crashedUpload(user, data, 2 * CHUNK, 2 * CHUNK)
    with open(upload['tempFile'], 'r+b') as fh:
        fh.truncate(CHUNK + 10)
    params = {'uploadId': str(upload['_id'])}
    resp = server.request(path='/file/offset', user=user, params=params)
    assert resp.json == {'offset': CHUNK + 10}
    assert Upload().load(upload['_id'])['received'] == 2 * CHUNK
    for offset in (CHUNK + 10, 2 * CHUNK):
        resp = server.request(
            path='/file/chunk', method='POST', user=user, body=data[offset:offset + CHUNK],
            params=dict(params, offset=offset), type='application/octet-stream')
        assert resp.output_status.startswith(b'400'), resp.json
    assert os.path.getsize(upload['tempFile']) == CHUNK + 10
    assert Upload().load(upload['_id'])['received'] == 2 * CHUNK
