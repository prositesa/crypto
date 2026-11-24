import base64,csv,hashlib,io,json,re,time,urllib.error,urllib.parse,urllib.request,xml.etree.ElementTree as ET,zipfile
prefix='data/futures/um/monthly/aggTrades/BTCUSDT/'
listing='https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?'+urllib.parse.urlencode({'prefix':prefix,'max-keys':'1000'})
last=0.0
def fetch(url,method='GET',limit=2097152):
    global last
    time.sleep(max(0,1-(time.monotonic()-last)))
    last=time.monotonic()
    request=urllib.request.Request(url,method=method,headers={'User-Agent':'trader-vps-public-metadata/1'})
    try:
        with urllib.request.urlopen(request,timeout=20) as response:
            headers={name:response.headers.get(name) for name in ['Content-Length','ETag','Last-Modified','Content-Type']}
            body=response.read(limit+1) if method!='HEAD' else b''
            if len(body)>limit: raise RuntimeError('bounded public metadata response exceeded limit')
            return {'status':response.status,'headers':headers},body
    except urllib.error.HTTPError as exc:
        return {'status':exc.code,'headers':{}},b''
meta,xml=fetch(listing)
assert meta['status']==200
tree=ET.fromstring(xml)
ns='{http://s3.amazonaws.com/doc/2006-03-01/}'
entries=[]
for element in tree.findall(ns+'Contents'):
    entries.append({name:element.findtext(ns+name) for name in ['Key','Size','ETag','LastModified']})
parts=[row for row in entries if row['Key'].endswith('.zip') and not re.fullmatch(re.escape(prefix)+r'BTCUSDT-aggTrades-\d{4}-\d{2}\.zip',row['Key'])]
assert tree.findtext(ns+'IsTruncated')=='false'
proof=[]
for row in parts:
    url='https://data.binance.vision/'+urllib.parse.quote(row['Key'],safe='/')
    record={'listing':row}
    record['checksum_response'],checksum=fetch(url+'.CHECKSUM',limit=4096)
    record['checksum_text']=checksum.decode('utf-8',errors='replace')
    record['head'],_=fetch(url,'HEAD')
    if int(row['Size'])<=2097152:
        record['body_response'],body=fetch(url)
        record['body_sha256']=hashlib.sha256(body).hexdigest()
        record['body_base64']=base64.b64encode(body).decode()
        if record['body_response']['status']==200:
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                record['members']=[{'name':m.filename,'size':m.file_size,'compressed_size':m.compress_size,'crc':m.CRC} for m in archive.infolist()]
                if sum(m.file_size for m in archive.infolist())<=2097152:
                    record['crc_failure']=archive.testzip()
                    record['contents']=[]
                    for member in archive.infolist():
                        if member.is_dir(): continue
                        content=archive.read(member)
                        record['contents'].append({'name':member.filename,'plain_sha256':hashlib.sha256(content).hexdigest(),
                            'bytes':len(content),'lines':len(content.splitlines()),'prefix_base64':base64.b64encode(content[:4096]).decode()})
    else:
        record['contents_unread']='larger than bounded metadata probe; requires range-based inspection'
    proof.append(record)
print('PUBLIC-S3-XML '+base64.b64encode(xml).decode(),flush=True)
print('PUBLIC-S3-PARTS '+json.dumps({'listing':meta,'entries':len(entries),'prefix':prefix,'unknown_count':len(parts),'proof':proof},separators=(',',':')),flush=True)
