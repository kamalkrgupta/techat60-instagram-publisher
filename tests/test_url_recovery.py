import unittest
from unittest.mock import patch,Mock
from test_system import Base
from publisher import Publisher
from meta_client import MetaClient,MetaError
class UrlRecoveryTests(Base):
 def test_hosted_recovery_does_not_send_binary_upload(self):
  job=self.ready_job();job=self.db.update(job['id'],'FAILED');meta=self.fake_meta();meta.create_url.return_value='url-container';meta.wait_finished.return_value='FINISHED'
  url='https://github.com/owner/repo/releases/download/reel-inputs/video.mp4'
  with patch('publisher.validate_video',return_value={}):result=Publisher(self.config,self.db,meta,source_url=url,thumb_offset_ms=2000).prepare_private(job)
  self.assertEqual(result['status'],'READY');self.assertIsNone(result['upload_uri']);meta.upload.assert_not_called();meta.create.assert_not_called();meta.publish.assert_not_called();meta.create_url.assert_called_once_with(url,job['caption'],thumb_offset_ms=2000)
 def test_staged_reel_publishes_once_and_reports_permalink_at_8pm(self):
  self.config.publish_time='20:00'
  self.config.publish_backend='github-actions'
  self.config.now.return_value=self.now.replace(minute=45)
  meta=self.fake_meta()
  meta.create_url.return_value='url-container'
  meta.wait_finished.return_value='FINISHED'
  permalink='https://www.instagram.com/reel/verified/'
  seed=meta.media.side_effect
  meta.media.side_effect=lambda ident: dict(id=ident,permalink=permalink,timestamp='2026-10-30T14:30:00+0000') if ident=='published-id' else seed(ident)
  publisher=Publisher(self.config,self.db,meta,source_url='https://github.com/o/r/releases/download/v/file.mp4')
  with patch.dict('os.environ',{'GITHUB_ACTIONS':'true'}), patch.object(self.config,'active',return_value=True), patch('publisher.validate_video'):
   self.assertEqual(publisher.stage_next()['status'],'READY')
   self.assertEqual(publisher.execute()['status'],'OUTSIDE_PUBLISH_WINDOW')
   meta.publish.assert_not_called()
   self.config.now.return_value=self.now.replace(hour=20)
   result=publisher.execute()
   self.assertEqual((result['status'],result['permalink']),('PUBLISHED',permalink))
   self.assertEqual(publisher.execute()['status'],'ALREADY_PUBLISHED_TODAY')
  meta.publish.assert_called_once_with('url-container')
 def test_lost_url_create_response_is_retained_as_uncertain(self):
  job=self.ready_job();job=self.db.update(job['id'],'FAILED');meta=self.fake_meta();meta.create_url.side_effect=MetaError('lost',uncertain=True)
  with patch('publisher.validate_video',return_value={}):
   with self.assertRaises(MetaError):Publisher(self.config,self.db,meta,source_url='https://github.com/o/r/releases/download/v/file.mp4').prepare_private(job)
  self.assertEqual(self.db.job(job['id'])['status'],'CREATE_UNKNOWN');meta.publish.assert_not_called()
 def test_url_create_rejects_other_hosts_before_network(self):
  meta=MetaClient(self.config);meta.request=Mock()
  with self.assertRaises(MetaError):meta.create_url('https://evil.example/file.mp4','caption')
  meta.request.assert_not_called()
 def test_url_create_uses_official_video_url_parameter(self):
  meta=MetaClient(self.config);meta.request=Mock(return_value={'id':'known'})
  url='https://github.com/o/r/releases/download/v/file.mp4';self.assertEqual(meta.create_url(url,'caption'),'known')
  data=meta.request.call_args.kwargs['data'];self.assertEqual(data['video_url'],url);self.assertNotIn('upload_type',data)
class HostedSourceGuards(unittest.TestCase):
 def test_only_this_repository_and_exact_hash_are_accepted(self):
  from cloud_runner import validated_source_url
  from github_store import CloudStateError
  entry={'sha256':'known','download_url':'https://github.com/owner/repo/releases/download/v/file.mp4'}
  self.assertEqual(validated_source_url('owner/repo',entry,'known',[]),entry['download_url'])
  with self.assertRaises(CloudStateError):validated_source_url('other/repo',entry,'known',[])
  with self.assertRaises(CloudStateError):validated_source_url('owner/repo',entry,'different',[])
 def test_unresolved_direct_upload_cannot_be_replaced(self):
  from cloud_runner import validated_source_url
  from github_store import CloudStateError
  entry={'sha256':'known','download_url':'https://github.com/owner/repo/releases/download/v/file.mp4'}
  for status in ('UPLOAD_UNKNOWN','PUBLISHING','PUBLISH_UNKNOWN'):
   with self.assertRaises(CloudStateError):validated_source_url('owner/repo',entry,'known',[{'status':status,'sha256':'known','upload_uri':None}])
 def test_daily_hosted_creation_can_retry_without_bypassing_publication_guard(self):
  from cloud_runner import validated_source_url
  from github_store import CloudStateError
  entry={'sha256':'known','download_url':'https://github.com/owner/repo/releases/download/v/file.mp4'}
  for status in ('CREATING','CREATE_UNKNOWN'):
   job={'status':status,'sha256':'known','upload_uri':None}
   self.assertEqual(validated_source_url('owner/repo',entry,'known',[job],retry_creation=True),entry['download_url'])
   with self.assertRaises(CloudStateError):validated_source_url('owner/repo',entry,'known',[job])
  for status in ('PUBLISHING','PUBLISH_UNKNOWN'):
   job={'status':status,'sha256':'known','upload_uri':None}
   with self.assertRaises(CloudStateError):validated_source_url('owner/repo',entry,'known',[job],retry_creation=True)
 def test_same_hosted_container_can_resume(self):
  from cloud_runner import validated_source_url
  entry={'sha256':'known','download_url':'https://github.com/owner/repo/releases/download/v/file.mp4'}
  self.assertEqual(validated_source_url('owner/repo',entry,'known',[{'status':'PROCESSING','sha256':'known','upload_uri':None}]),entry['download_url'])
if __name__=='__main__':unittest.main()
