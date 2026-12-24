#!/usr/bin/env python3
"""Exercise two unpacked SPKs with a disposable grain and loopback HTTP."""
import contextlib
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time

import requests
from PIL import Image


@contextlib.contextmanager
def launch(root, data):
    data.mkdir(exist_ok=True)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    config = Path('opt/app/.sandstorm/service-config/nginx.conf')
    local = data.parent / 'nginx.conf'
    local.write_text((root / config).read_text()
                     .replace('listen 8000', f'listen 127.0.0.1:{port}')
                     .replace('listen [::]:8000 default_server ipv6only=on;', ''))
    cmd = ['bwrap', '--die-with-parent', '--unshare-pid', '--ro-bind', root, '/',
           '--bind', data, '/var', '--dev', '/dev', '--proc', '/proc', '--tmpfs', '/tmp',
           '--ro-bind', local, '/' + str(config), '--clearenv',
           '--setenv', 'PATH', '/usr/bin:/bin', '--setenv', 'HOME', '/var',
           '/opt/app/.sandstorm/launcher.sh']
    start = time.monotonic()
    process = subprocess.Popen(cmd)
    try:
        with requests.Session() as client:
            client.trust_env = False
            client.headers.update({'Host': 'localhost', 'X-Sandstorm-Username': 'Example',
                                   'X-Sandstorm-User-Id': 'abc123',
                                   'X-Sandstorm-Permissions': 'sysop',
                                   'X-Sandstorm-Tab-Id': '1234567890abcdef' * 2})
            url = f'http://127.0.0.1:{port}'

            def api(**args):
                response = client.post(url + '/api.php', data=dict(args, format='json'), timeout=20)
                response.raise_for_status()
                result = response.json()
                assert 'error' not in result, result
                return result

            while True:
                if process.poll() is not None or time.monotonic() - start > 90:
                    raise RuntimeError('Grain failed to start')
                try:
                    response = client.get(url + '/index.php?title=Main_Page', timeout=20)
                    break
                except requests.ConnectionError:
                    time.sleep(.01)
            response.raise_for_status()
            assert 'firstHeading' in response.text
            print(f'{root.name} {data.name} to first page: {time.monotonic()-start:.3f}s')
            yield api, client, url
    finally:
        process.terminate()
        process.wait(timeout=10)


class FormFields(HTMLParser):
    """Collect MediaWiki form fields as rendered, without fetching an API token."""

    def __init__(self):
        super().__init__()
        self.fields = {}

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        name = attr.get('name', '')
        if tag == 'input' and attr.get('type') == 'hidden' and name.startswith('wp'):
            self.fields[name] = attr.get('value', '')


def check_first_submissions(api, client, url):
    # Each form gets a new Sandstorm tab. An API token request or a retry
    # would persist the session and mask a failure on the first POST.
    def submit(tab, page, target, values, files=None):
        headers = {**client.headers, 'X-Sandstorm-Tab-Id': tab}
        form = FormFields()
        with requests.Session() as browser:
            browser.trust_env = False
            browser.headers.update(headers)
            response = browser.get(url + '/index.php', params=page, timeout=10)
            response.raise_for_status()
            form.feed(response.text)
            assert form.fields.get('wpEditToken')
            response = browser.post(url + '/index.php', params=target,
                                    data={**form.fields, **values}, files=files,
                                    allow_redirects=False, timeout=20)
            assert response.is_redirect, (target, response.status_code)

    title = 'First submission'
    submit('a' * 32, dict(title=title, action='edit'), dict(title=title, action='submit'),
           dict(wpTextbox1='Saved on first submit', wpSave='Save changes'))
    page = api(action='query', titles=title, prop='revisions', rvprop='content', rvslots='main',
               formatversion=2)['query']['pages'][0]
    assert page['revisions'][0]['slots']['main']['content'] == 'Saved on first submit'

    upload = dict(title='Special:Upload')
    png = BytesIO()
    Image.new('RGB', (64, 32), 'green').save(png, format='PNG')
    name = 'FirstSubmit.png'
    submit('b' * 32, upload, upload,
           dict(wpSourceType='file', wpDestFile=name, wpUpload='Upload file'),
           files={'wpUploadFile': (name, png.getvalue(), 'image/png')})
    file = api(action='query', titles='File:' + name, prop='imageinfo', iiprop='size',
               formatversion=2)['query']['pages'][0]
    assert file['imageinfo'][0]['size'] == len(png.getvalue())


def edit(api, content):
    token = api(action='query', meta='tokens')['query']['tokens']['csrftoken']
    result = api(action='edit', title='Migration', text=content, token=token)
    assert result['edit']['result'] == 'Success'


def check(api, version):
    info = api(action='query', meta='siteinfo|userinfo', uiprop='groups')['query']
    assert info['general']['generator'] == 'MediaWiki ' + version
    assert 'sysop' in info['userinfo']['groups']
    return info['userinfo']['id']


def check_patch_upgrade(root, data, version):
    # Exercise version dispatch without requiring a future release tarball.
    series, patch = version.rsplit('.', 1)
    future = f'{series}.{int(patch) + 1}'
    target = data.parent / 'version.txt'
    target.write_text(future)
    marker = data / 'VERSION'
    cmd = ['bwrap', '--ro-bind', root, '/', '--bind', data, '/var', '--dev', '/dev',
           '--proc', '/proc', '--tmpfs', '/tmp', '--clearenv', '--setenv', 'PATH', '/usr/bin:/bin']
    launch_seed = ['/opt/app/.sandstorm/launcher.sh', '--seed']
    subprocess.run(cmd + ['--ro-bind', target, '/opt/app/.sandstorm/version.txt'] + launch_seed,
                   check=True, timeout=60)
    assert marker.read_text().strip() == future
    result = subprocess.run(cmd + launch_seed, capture_output=True, timeout=10)
    assert result.returncode and b'Cannot upgrade grain' in result.stderr
    assert marker.read_text().strip() == future


def check_revocation(data, client, url):
    # Make MediaWiki's group removal return false for a single request.
    with sqlite3.connect(data / 'wiki/wiki.sqlite') as db:
        db.execute("""CREATE TRIGGER block_removal BEFORE DELETE ON user_groups
                      WHEN OLD.ug_group='sysop' BEGIN SELECT RAISE(IGNORE); END""")
    client.headers['X-Sandstorm-Permissions'] = ''
    response = client.get(url + '/index.php?title=Main_Page', timeout=10)
    assert response.status_code == 503, response.status_code
    assert 'Could not synchronize Sandstorm permissions' in response.text
    with sqlite3.connect(data / 'sandstorm-extension.sqlite') as db:
        assert db.execute("SELECT permissions FROM sandstorm_user WHERE user_id = ?",
                          ('logged-in-abc123',)).fetchone() == ('sysop',)
    with sqlite3.connect(data / 'wiki/wiki.sqlite') as db:
        db.execute('DROP TRIGGER block_removal')


def check_thumbnail(api, client, url, filename, content, frames):
    token = api(action='query', meta='tokens')['query']['tokens']['csrftoken']
    result = client.post(url + '/api.php', files={'file': (filename, content)},
                         data=dict(action='upload', filename=filename, token=token,
                                   format='json', ignorewarnings=1), timeout=20).json()
    assert result['upload']['result'] == 'Success', result
    pages = api(action='query', titles='File:' + filename, prop='imageinfo',
                iiprop='url', iiurlwidth=32)['query']['pages']
    info = next(iter(pages.values()))['imageinfo'][0]
    assert 'thumburl' in info, info

    def download(key):
        response = client.get(url + '/images/' + info[key].split('/images/')[1], timeout=10)
        response.raise_for_status()
        return response.content

    assert download('url') == content
    with Image.open(BytesIO(download('thumburl'))) as thumb:
        assert thumb.width == 32 and thumb.n_frames == frames, (thumb.size, thumb.n_frames)


def test(old, new, tmp):
    for root in old, new:
        for name in ['sandstorm-http-bridge', 'sandstorm-http-bridge-config', 'sandstorm-manifest']:
            assert (root / name).is_file()
    version = Path('.sandstorm/version.txt').read_text().strip()
    data = tmp / 'existing'
    with launch(old, data) as (api, client, url):
        uid = check(api, '1.37.4')
        edit(api, 'Original')
        edit(api, 'Revised')
    with launch(old, data) as (api, client, url):
        assert check(api, '1.37.4') == uid
    secret = (data / 'wgSecretKey.php').read_bytes()
    with launch(new, data) as (api, client, url):
        assert check(api, version) == uid
        assert (data / 'wgSecretKey.php').read_bytes() == secret
        edit(api, 'Upgraded')
    marker = data / 'VERSION'
    assert marker.read_text().strip() == version
    timestamp = marker.stat().st_mtime_ns
    with launch(new, data) as (api, client, url):
        assert marker.stat().st_mtime_ns == timestamp
        pages = api(action='query', titles='Migration', prop='revisions',
                    rvprop='content|user', rvlimit=10)['query']['pages']
        revisions = next(iter(pages.values()))['revisions']
        assert [r['*'] for r in revisions] == ['Upgraded', 'Revised', 'Original']
        assert all(r['user'] == 'Example' for r in revisions)
        rest = client.get(url + '/rest.php/v1/page/Main_Page', timeout=10)
        rest.raise_for_status()
        assert rest.json()['key'] == 'Main_Page'
        check_first_submissions(api, client, url)
        check_revocation(data, client, url)
        groups = api(action='query', meta='userinfo', uiprop='groups')['query']['userinfo']['groups']
        assert 'sysop' not in groups, groups
        client.headers['X-Sandstorm-Permissions'] = 'sysop'
        assert check(api, version) == uid
    with sqlite3.connect(data / 'wiki/wiki.sqlite') as db:
        assert db.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
    with launch(new, tmp / 'fresh') as (api, client, url):
        check(api, version)
        check_first_submissions(api, client, url)
        edit(api, 'Fresh')
        png = Path('.sandstorm/sandstorm-screenshot.png').read_bytes()
        check_thumbnail(api, client, url, 'Example.png', png, 1)
        gif = BytesIO()
        Image.new('RGB', (128, 64), 'red').save(
            gif, format='GIF', save_all=True, duration=250, loop=0,
            append_images=[Image.new('RGB', (128, 64), 'blue')])
        check_thumbnail(api, client, url, 'Frames.gif', gif.getvalue(), 2)
    check_patch_upgrade(new, tmp / 'fresh', version)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        test(Path(sys.argv[1]), Path(sys.argv[2]), Path(folder))
