import os, unittest
from unittest.mock import patch, MagicMock
import cloud_verify as c
class CloudTests(unittest.TestCase):
 def test_inventory_no_secrets(self):
  with patch.dict(os.environ,{'DATABASE_URL':'secret-value'},clear=True):
   self.assertTrue(c.inventory()['DATABASE_URL']);self.assertNotIn('secret-value',str(c.inventory()))
 def test_missing_s3(self):
  with patch.dict(os.environ,{},clear=True):
   with self.assertRaises(ValueError):c.check_storage()
 def test_cleanup_on_read_error(self):
  import media
  store=MagicMock();store.get.side_effect=RuntimeError('read error')
  with patch.dict(os.environ,{'TF_MEDIA_MODE':'s3'}),patch.object(media,'storage',return_value=store):
   with self.assertRaises(RuntimeError):c.check_storage()
  store.delete.assert_called_once_with(store.put.call_args.args[0])
if __name__=='__main__':unittest.main(verbosity=2)
