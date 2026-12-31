import hashlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
import gitee_sync as sync


class SyncTest(unittest.TestCase):
    def test_assets(self):
        name = "test.zip"
        binary = b"example"
        digest = hashlib.sha256(binary).hexdigest()
        sync.check_pair(name, binary, (digest + "  test.zip").encode())
        for checksum in ["", digest + "  other.zip", "0"*64]:
            with self.assertRaises(ValueError):
                sync.check_pair(name, binary, checksum.encode())

    def test_release_retry(self):
        remote = {}
        payload = {"test.zip": b"abc", "test.zip.sha256":hashlib.sha256(b"abc").hexdigest().encode()}
        metadata = {"tag_name":"v1.0.0", "name":"demo", "body":"notes", "prerelease":True}
        source = dict(metadata, assets=[dict(name=k, browser_download_url=k, digest="sha256:"+hashlib.sha256(v).hexdigest()) for k,v in payload.items()])
        writes = []
        def api(url, fields=None, upload=None, optional=False):
            if fields is not None:
                writes.append(url)
                if upload:
                    name, data = upload
                    self.assertEqual(payload[name], data)
                    remote["assets"].append(dict(name=name, browser_download_url=name))
                else:
                    remote.update(metadata, id=1, assets=[])
            return remote or None
        with patch.object(sync,"request",api), patch.object(sync,"download",payload.get):
            sync.sync_release(source,True)
            self.assertFalse(writes)
            sync.sync_release(source,False)
            self.assertEqual(len(writes),3)
            sync.sync_release(source,False)
            self.assertEqual(len(writes),3)
            remote["body"]="local changes"
            with self.assertRaises(ValueError):
                sync.sync_release(source,False)

    def test_incomplete(self):
        with patch.object(sync, "request", return_value=None) as api:
            for names in [[], ["demo.zip"], ["demo.zip.sha256"]]:
                with self.assertRaisesRegex(ValueError, "ZIP"):
                    sync.sync_release(dict(tag_name="v1.0.0", name="demo", body="demo",
                                           assets=[dict(name=n) for n in names]), False)
            self.assertTrue(all(len(call.args) == 1 for call in api.call_args_list))

    def test_conflict(self):
        def fake(*args):
            return {"rev-parse":"head","ls-remote":"head refs/heads/main\nother refs/tags/v1.0.0","tag":"v1.0.0"}[args[0]]
        with patch.object(sync,"git",fake),patch.object(sync,"request",return_value={"workflow_runs":[{"conclusion":"success"}]}):
            with self.assertRaisesRegex(ValueError,"标签冲突"):
                sync.main()


if __name__ == "__main__":
    unittest.main()
