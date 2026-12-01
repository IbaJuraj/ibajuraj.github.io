#!/usr/bin/env python3
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from asc_media_sync import media_record, image_info, persist
from asc_media_optimize import encode_png, optimize_media, apply_staged, checked_media_records
from asc_localization_preview import PUBLIC_IDS
from import_media_candidate import read_bundle


def fixture():
    im=Image.new("RGBA",(240,480),(12,34,56,255))
    im.putpixel((0,0),(89,45,19,0))
    buffer=io.BytesIO()
    im.save(buffer,format="PNG",compress_level=0)
    data=buffer.getvalue()
    item=media_record("lexdrive",data,"screenshot")
    release={"version":"1.0","date":"2026-01-01T00:00:00Z","history":[]}
    base={"schemaVersion":1,"apps":{slug:{"id":app_id,"name":slug,"locales":{"sk":dict(release)}} for slug,app_id in PUBLIC_IDS.items()}}
    candidate=json.loads(json.dumps(base))
    candidate["apps"]["lexdrive"]["verifiedMedia"]={"galleries":{"sk":{
        "version":release["version"],"date":release["date"],"source":"app-store-connect","language":"sk",
        "method":"asset-library","displayGroup":"IPHONE_FACE_ID_LARGE_PROFILE","images":[item]}}}
    return data,item,base,candidate


class MediaOptimizerTests(unittest.TestCase):
    def test_lossless(self):
        data,item,_,_=fixture()
        record,encoded=encode_png(data,item,"lexdrive")
        self.assertEqual(record["encoding"],"webp-lossless-v1")
        self.assertEqual(record["sourceSha256"],item["sha256"])
        self.assertLess(len(encoded),len(data))
        self.assertEqual(image_info(encoded),("webp",240,480))
        with Image.open(io.BytesIO(data)) as original, Image.open(io.BytesIO(encoded)) as decoded:
            self.assertEqual(decoded.convert("RGBA").tobytes(),original.convert("RGBA").tobytes())
        with self.assertRaises(ValueError):image_info(encoded[:-1])
        lossy=io.BytesIO()
        Image.new("RGB",(240,480),"red").save(lossy,format="WEBP",quality=75)
        with self.assertRaises(ValueError):image_info(lossy.getvalue())
        with self.assertRaises(ValueError):encode_png(data,dict(item,sha256="0"*64),"lexdrive")

    def test_reuse_and_hold(self):
        data,item,_,candidate=fixture()
        out,blobs=optimize_media(candidate,{item["path"]:data})
        self.assertEqual(len(blobs),1)
        self.assertNotIn(item["path"],blobs)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);persist(root,blobs)
            with patch("asc_media_optimize.encode_png",side_effect=AssertionError("Must reuse")):
                new,again=optimize_media(candidate,{item["path"]:data},cache=out,root=root)
            self.assertEqual((out,blobs),(new,again))
            self.assertEqual(optimize_media(out,{},cache=out,root=root),(out,{}))

    def test_staged_candidate_and_wrong_base(self):
        data,item,base,candidate=fixture()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)/"repo";stage=Path(directory)/"stage"
            cp=root/"assets/appstore/catalog.json";cp.parent.mkdir(parents=True)
            cp.write_text(json.dumps(base))
            stage.mkdir();(stage/"catalog.json").write_text(json.dumps(candidate))
            persist(stage,{item["path"]:data})
            result=apply_staged(root,stage)
            self.assertEqual(result["appleWrites"],0)
            self.assertLess(result["storedBytes"],result["sourceBytes"])
            out=json.loads(cp.read_text())
            records=checked_media_records(out)
            self.assertEqual(len(records),1)
            rec=records[0][2]
            self.assertTrue((root/rec["path"]).is_file())
            self.assertFalse((root/item["path"]).exists())
            self.assertEqual((stage/item["path"]).read_bytes(),data)
            modified=json.loads(cp.read_text());modified["apps"]["lexdrive"]["name"]="changed"
            cp.write_text(json.dumps(modified));before=cp.read_bytes()
            with self.assertRaises(ValueError):apply_staged(root,stage)
            self.assertEqual(cp.read_bytes(),before)

    def test_import_digest_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory)/"bad.zip";file.write_bytes(b"not authorized")
            with self.assertRaisesRegex(ValueError,"SHA-256 mismatch"):
                read_bundle(file,"0"*64,b"{}")


if __name__=="__main__":unittest.main()
