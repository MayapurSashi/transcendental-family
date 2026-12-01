"""Private media adapter. No public URLs; authenticated API streams bytes."""
import os, re, io, base64, binascii
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError
MAX_BYTES=4*1024*1024
Image.MAX_IMAGE_PIXELS=16_000_000

def prepare(kind, encoded):
    if not isinstance(encoded,str) or len(encoded)>4*((MAX_BYTES+2)//3):raise ValueError('File exceeds 4 MiB')
    try: data=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error):raise ValueError('Invalid file encoding')
    if not data or len(data)>MAX_BYTES:raise ValueError('Invalid file size')
    if kind=='photo':
        try:
            with Image.open(io.BytesIO(data)) as im:
                if im.format not in {'JPEG','PNG','WEBP'} or im.width*im.height>16_000_000:raise ValueError('Unsupported image')
                im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1024,1024));out=io.BytesIO();im.save(out,'JPEG',quality=82);return out.getvalue(),'image/jpeg'
        except (OSError,Image.DecompressionBombError,UnidentifiedImageError):raise ValueError('Invalid image')
    if kind=='document' and data.startswith(b'%PDF-'):return data,'application/pdf'
    raise ValueError('Only photos and PDF documents are accepted')

def storage():
    if os.getenv('TF_MEDIA_MODE','disabled')=='local':return Local(Path(os.environ['TF_MEDIA_DIR']))
    if os.getenv('TF_MEDIA_MODE')=='s3':return S3()
    raise ValueError('Media storage not configured')

class Local:
    def __init__(self,root):self.root=root;root.mkdir(mode=0o700,parents=True,exist_ok=True)
    def path(self,key):
        if not re.fullmatch('[0-9a-f]{32}',key):raise ValueError('Invalid object key')
        return self.root/key
    def put(self,key,data,mime):
        with self.path(key).open('xb') as f:f.write(data)
    def get(self,key):return self.path(key).read_bytes()
    def delete(self,key):self.path(key).unlink(missing_ok=True)

class S3:
    def __init__(self):
        import boto3
        from botocore.config import Config
        endpoint=os.environ['TF_S3_ENDPOINT'];self.bucket=os.environ['TF_S3_BUCKET']
        if not endpoint.startswith('https://'):raise ValueError('HTTPS storage endpoint required')
        self.client=boto3.client('s3',endpoint_url=endpoint,region_name=os.environ['TF_S3_REGION'],aws_access_key_id=os.environ['TF_S3_ACCESS_KEY_ID'],aws_secret_access_key=os.environ['TF_S3_SECRET_ACCESS_KEY'],config=Config(signature_version='s3v4',s3={'addressing_style':'path'},connect_timeout=10,read_timeout=20))
    def put(self,key,data,mime):self.client.put_object(Bucket=self.bucket,Key=key,Body=data,ContentType=mime)
    def get(self,key):
        result=self.client.get_object(Bucket=self.bucket,Key=key)
        with result['Body'] as body:return body.read(MAX_BYTES+1)
    def delete(self,key):self.client.delete_object(Bucket=self.bucket,Key=key)
