"""Download the designated XLSX using an ephemeral OAuth access token."""
import os, json, sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request,urlopen
from urllib.error import HTTPError
MIME='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
def run():
    file_id=os.environ.get('DRIVE_FILE_ID','')
    token=os.environ.get('DRIVE_ACCESS_TOKEN','')
    if not file_id or not token: raise ValueError('DRIVE_FILE_ID or WIF access token missing')
    url='https://www.googleapis.com/drive/v3/files/'+quote(file_id,safe='')
    def fetch(suffix):
        return urlopen(Request(url+suffix,headers={'Authorization':'Bearer '+token}),timeout=60)
    with fetch('?fields=mimeType,size,md5Checksum,trashed') as r: meta=json.load(r)
    if meta.get('mimeType')!=MIME or meta.get('trashed') or int(meta.get('size',0))>10_000_000: raise ValueError('Source must be a non-trashed XLSX under 10 MB')
    with fetch('?alt=media') as r: data=r.read(10_000_001)
    if not data.startswith(b'PK') or len(data)>10_000_000: raise ValueError('Invalid XLSX')
    import hashlib
    if meta.get('md5Checksum') and hashlib.md5(data).hexdigest()!=meta['md5Checksum']: raise ValueError('File changed during download; retry next run')
    dest=Path(sys.argv[1]);dest.write_bytes(data)
    print('Private Drive workbook downloaded to runner temporary storage.')
try: run()
except HTTPError as e: print(f'Drive request failed: HTTP {e.code}',file=sys.stderr);sys.exit(1)
except (ValueError,OSError,KeyError) as e: print(f'Download stopped: {e}',file=sys.stderr);sys.exit(1)
