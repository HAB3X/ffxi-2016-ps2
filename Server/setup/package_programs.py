#!/usr/bin/env python3
"""Make Server/programs/<windows|linux>: the ready-made server programs and database that the release ships, so a
player on Windows or Linux only needs Python (the same as on a Mac). Run by the "Release programs" GitHub workflow
after the game servers were built into Server/lsb.

    python package_programs.py windows|linux

What goes in Server/programs/<os>/:
  xi_connect, xi_search, xi_world, xi_map   the four game servers (built from Server/lsb)
  Windows: every DLL they load that Windows does not have itself (incl. the Visual C++ runtime)
  Linux:   lib/ with every shared library they load except the C library itself; the programs find it through
           their run path ($ORIGIN/lib), so nothing has to be installed
  mariadb/                                   the database program (official MariaDB build, trimmed)
           Linux: lib/fallback/<name>/ holds the few system libraries some distributions lack; server_control.py
           adds one to the search path only when that computer has none of its own
"""
import glob
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

SERVER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LSB = os.path.join(SERVER, 'lsb')
PROGRAMS = ['xi_connect', 'xi_search', 'xi_world', 'xi_map']
MARIADB_VERSION = '11.4.7'                                   # long-term support until 2029
MARIADB_URL = {
    'windows': 'https://archive.mariadb.org/mariadb-{v}/winx64-packages/mariadb-{v}-winx64.zip',
    'linux': 'https://archive.mariadb.org/mariadb-{v}/bintar-linux-systemd-x86_64/mariadb-{v}-linux-systemd-x86_64.tar.gz',
}
# what the Server App uses from MariaDB (server_control.find_mariadb, _init_database_files, sql, backups)
MARIADB_TOOLS = ['mariadbd', 'mariadb', 'mariadb-install-db', 'mariadb-admin', 'mariadb-dump', 'my_print_defaults', 'resolveip']
# Windows: DLLs every Windows 10/11 has (lower case). Anything else a program loads must be shipped next to it.
WINDOWS_SYSTEM = {'kernel32.dll', 'user32.dll', 'advapi32.dll', 'ws2_32.dll', 'shell32.dll', 'ole32.dll', 'oleaut32.dll',
                  'crypt32.dll', 'bcrypt.dll', 'secur32.dll', 'iphlpapi.dll', 'dbghelp.dll', 'psapi.dll', 'shlwapi.dll',
                  'userenv.dll', 'ntdll.dll', 'gdi32.dll', 'rpcrt4.dll', 'version.dll', 'winmm.dll', 'normaliz.dll',
                  'wldap32.dll', 'mswsock.dll', 'ucrtbase.dll', 'comdlg32.dll', 'imm32.dll', 'setupapi.dll', 'cfgmgr32.dll',
                  'powrprof.dll', 'pdh.dll', 'netapi32.dll', 'dnsapi.dll', 'wsock32.dll', 'ncrypt.dll', 'shcore.dll'}
# Linux: libraries that belong to the C library and must come from the player's own system
LINUX_SYSTEM = ('linux-vdso', 'ld-linux', 'libc.so', 'libm.so', 'libpthread.so', 'libdl.so', 'librt.so', 'libresolv.so',
                'libutil.so', 'libanl.so')
# Linux: system libraries MariaDB's official build loads that some distributions lack (Fedora/Arch dropped
# libcrypt.so.1; minimal systems have no libsystemd). Shipped as fallbacks, used only when missing.
LINUX_FALLBACK = {'libcrypt.so.1': 'libcrypt', 'libsystemd.so.0': 'libsystemd'}


def say(*a):
    print(*a, flush=True)


def fresh_dir(path):
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path


def download(url, dest):
    say('downloading', url)
    with urllib.request.urlopen(url, timeout=600) as r, open(dest, 'wb') as f:
        shutil.copyfileobj(r, f, 1 << 20)
    return dest


# ---------------------------------------------------------------- Windows
def pe_imports(path):
    import pefile                                            # pip install pefile (the workflow does)
    pe = pefile.PE(path, fast_load=True)
    pe.parse_data_directories([pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT'],
                               pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT']])
    names = [e.dll.decode() for e in getattr(pe, 'DIRECTORY_ENTRY_IMPORT', [])]
    names += [e.dll.decode() for e in getattr(pe, 'DIRECTORY_ENTRY_DELAY_IMPORT', [])]
    return names


def windows_runtime_dirs():
    """Folders holding the app-local Visual C++ runtime DLLs (msvcp140.dll, vcruntime140.dll, ...)."""
    out = []
    redist = os.environ.get('VCToolsRedistDir')
    if redist:
        out += glob.glob(os.path.join(redist, 'x64', 'Microsoft.VC*.CRT'))
    for base in (os.environ.get('ProgramFiles', r'C:\Program Files'), os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')):
        out += sorted(glob.glob(os.path.join(base, 'Microsoft Visual Studio', '*', '*', 'VC', 'Redist', 'MSVC', '*', 'x64',
                                             'Microsoft.VC*.CRT')), reverse=True)
    out.append(os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32'))
    return out


def copy_windows_dependencies(folder, search):
    """Copy into `folder` every DLL the .exe/.dll files there load that Windows lacks; fail if one cannot be found."""
    missing, done = set(), set()
    todo = [p for p in glob.glob(os.path.join(folder, '*')) if p.lower().endswith(('.exe', '.dll'))]
    while todo:
        path = todo.pop()
        for dll in pe_imports(path):
            low = dll.lower()
            if low in done or low in WINDOWS_SYSTEM or low.startswith(('api-ms-win-', 'ext-ms-')):
                continue
            done.add(low)
            if os.path.exists(os.path.join(folder, dll)):
                continue
            src = next((os.path.join(d, n) for d in search for n in os.listdir(d) if n.lower() == low), None) \
                if search else None
            if not src:
                missing.add(dll)
                continue
            dst = os.path.join(folder, os.path.basename(src))
            shutil.copy2(src, dst)
            say('  +', os.path.basename(src), 'from', os.path.dirname(src))
            todo.append(dst)
    if missing:
        sys.exit('These DLLs are loaded but could not be found to ship: ' + ', '.join(sorted(missing)))


def package_windows(out):
    for p in PROGRAMS:
        shutil.copy2(os.path.join(LSB, p + '.exe'), out)
    search = [d for d in [LSB] + glob.glob(os.path.join(LSB, 'build*', '**', 'bin'), recursive=True) + windows_runtime_dirs()
              if os.path.isdir(d)]
    copy_windows_dependencies(out, search)
    # the Visual C++ runtime comes as a set: ship all of it, not only what the import tables name directly
    for d in windows_runtime_dirs()[:1]:
        for dll in glob.glob(os.path.join(d, '*.dll')):
            shutil.copy2(dll, out)

    tmp = fresh_dir(os.path.join(SERVER, '.package-tmp'))
    zpath = download(MARIADB_URL['windows'].format(v=MARIADB_VERSION), os.path.join(tmp, 'mariadb.zip'))
    with zipfile.ZipFile(zpath) as z:
        z.extractall(tmp)
    src = glob.glob(os.path.join(tmp, 'mariadb-*-winx64'))[0]
    db = fresh_dir(os.path.join(out, 'mariadb'))
    os.makedirs(os.path.join(db, 'bin'))
    for t in MARIADB_TOOLS:
        exe = os.path.join(src, 'bin', t + '.exe')
        if os.path.exists(exe):
            shutil.copy2(exe, os.path.join(db, 'bin'))
    for dll in glob.glob(os.path.join(src, 'bin', '*.dll')):
        shutil.copy2(dll, os.path.join(db, 'bin'))
    shutil.copytree(os.path.join(src, 'share'), os.path.join(db, 'share'))
    shutil.copytree(os.path.join(src, 'lib', 'plugin'), os.path.join(db, 'lib', 'plugin'),
                    ignore=shutil.ignore_patterns('*.pdb', '*.lib'))
    copy_windows_dependencies(os.path.join(db, 'bin'), windows_runtime_dirs())
    shutil.rmtree(tmp)


# ---------------------------------------------------------------- Linux
def ldd(path, env=None):
    """{soname: resolved path or None} for one ELF file."""
    r = subprocess.run(['ldd', path], capture_output=True, text=True, env=env)
    out = {}
    for line in r.stdout.splitlines():
        line = line.strip()
        if '=>' in line:
            name, rest = [s.strip() for s in line.split('=>', 1)]
            target = rest.split(' (')[0].strip()
            out[name] = None if target == 'not found' else target
    return out


def is_system(soname):
    return soname.startswith(LINUX_SYSTEM)


def package_linux(out):
    lib = os.path.join(out, 'lib')
    os.makedirs(lib)
    for p in PROGRAMS:
        shutil.copy2(os.path.join(LSB, p), out)
    todo = [os.path.join(out, p) for p in PROGRAMS]
    seen = set()
    while todo:
        path = todo.pop()
        for name, target in ldd(path).items():
            if is_system(name) or name in seen:
                continue
            seen.add(name)
            if not target:
                sys.exit('%s needs %s, which this build machine does not have.' % (os.path.basename(path), name))
            dst = os.path.join(lib, name)
            shutil.copy2(os.path.realpath(target), dst)
            os.chmod(dst, 0o755)
            say('  + lib/' + name)
            todo.append(dst)
    for p in PROGRAMS:
        subprocess.run(['patchelf', '--set-rpath', '$ORIGIN/lib', os.path.join(out, p)], check=True)
    for so in glob.glob(os.path.join(lib, '*')):
        subprocess.run(['patchelf', '--set-rpath', '$ORIGIN', so], check=True)

    tmp = fresh_dir(os.path.join(SERVER, '.package-tmp'))
    tpath = download(MARIADB_URL['linux'].format(v=MARIADB_VERSION), os.path.join(tmp, 'mariadb.tar.gz'))
    with tarfile.open(tpath) as t:
        t.extractall(tmp, filter='tar') if hasattr(tarfile, 'data_filter') else t.extractall(tmp)
    src = glob.glob(os.path.join(tmp, 'mariadb-*-linux-systemd-x86_64'))[0]
    db = fresh_dir(os.path.join(out, 'mariadb'))
    os.makedirs(os.path.join(db, 'bin'))
    for t in MARIADB_TOOLS:
        for d in ('bin', 'scripts'):
            f = os.path.join(src, d, t)
            if os.path.exists(f):
                shutil.copy2(f, os.path.join(db, 'bin'), follow_symlinks=True)
                break
    shutil.copytree(os.path.join(src, 'share'), os.path.join(db, 'share'),
                    ignore=shutil.ignore_patterns('mysql-test', 'man', 'doc', 'aclocal'))
    shutil.copytree(os.path.join(src, 'lib', 'plugin'), os.path.join(db, 'lib', 'plugin'))
    for soname, sub in LINUX_FALLBACK.items():
        target = ldd(os.path.join(db, 'bin', 'mariadbd')).get(soname)
        if target:
            d = os.path.join(db, 'lib', 'fallback', sub)
            os.makedirs(d, exist_ok=True)
            shutil.copy2(os.path.realpath(target), os.path.join(d, soname))
            say('  + mariadb/lib/fallback/%s/%s' % (sub, soname))
    shutil.rmtree(tmp)


def main(argv):
    if len(argv) != 2 or argv[1] not in ('windows', 'linux'):
        sys.exit(__doc__)
    osname = argv[1]
    out = fresh_dir(os.path.join(SERVER, 'programs', osname))
    (package_windows if osname == 'windows' else package_linux)(out)
    total = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(out) for f in fs)
    say('Server/programs/%s ready: %.0f MB' % (osname, total / 1e6))


if __name__ == '__main__':
    main(sys.argv)
