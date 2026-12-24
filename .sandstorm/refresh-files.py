"""Print the baseline spk file list from the provisioned Debian guest."""
from pathlib import Path
import re
import subprocess

config = Path('/opt/app/.sandstorm')
paths = {'bin', 'lib', 'lib64', 'sandstorm-manifest', 'sandstorm-http-bridge',
         'sandstorm-http-bridge-config'}


def include(path):
    # Debian uses merged /usr and alternatives. Include both links and targets.
    path = path.parent.resolve(strict=True) / path.name
    if not path.exists():
        raise FileNotFoundError(path)
    paths.add(str(path).lstrip('/'))
    if path.is_symlink():
        include(path.parent / path.readlink())


for name in ('launcher.sh', 'version.txt', 'service-config/fpm.conf', 'service-config/php.ini',
             'service-config/nginx.conf', 'service-config/mime.types'):
    include(config / name)

programs = 'bash sh stat cp mv mkdir sleep rm diff diff3 php timeout magick'
binaries = [Path('/usr/bin') / name for name in programs.split()]
binaries.extend([Path('/usr/sbin/nginx'), Path('/usr/sbin/php-fpm8.4')])
php_ini = (config / 'service-config/php.ini').read_text()
for name in re.findall(r'^(?:zend_)?extension=(\w+)', php_ini, re.MULTILINE):
    binaries.append(Path('/usr/lib/php/20240924') / (name + '.so'))

# ImageMagick discovers these modules via libtool at runtime.
for name in 'bmp gif heic icon info jpeg miff png pnm tiff webp xc'.split():
    [module] = Path('/usr/lib/x86_64-linux-gnu').glob(f'ImageMagick-7.*/modules-Q16/coders/{name}.so')
    binaries.append(module)
    include(module.with_suffix('.la'))
for directory in ('/etc/ImageMagick-7', '/usr/share/ImageMagick-7'):
    for path in Path(directory).glob('*.xml'):
        include(path)

for binary in binaries:
    include(binary)
    deps = subprocess.check_output(['ldd', binary], text=True)
    if 'not found' in deps:
        raise RuntimeError(deps)
    for lib in re.findall(r'(/\S+) \(0x', deps):
        include(Path(lib))

print('\n'.join(sorted(paths)))
