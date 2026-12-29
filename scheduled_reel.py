"""Explicit same-day scheduling and captions in the encrypted ledger."""
import json,os,time
from datetime import date,datetime,timedelta
from github_store import CloudStateError

def planned_caption(c,db,video,captioner,recent=(),strict=True):
 value=db.setting('scheduled_reel:'+c.now().date().isoformat())
 if not value:return captioner.generate(video,recent)
 plan=json.loads(value)
 if plan.get('account_id')!=c.account_id:raise CloudStateError('Scheduled Reel account mismatch.')
 if plan.get('sha256')!=video.sha256:
  if strict:raise CloudStateError('Selected content differs from the scheduled Reel.')
  return captioner.generate(video,recent)
 at=datetime.fromisoformat(plan['publishAt']);target=c.daily_target()
 if at!=target:raise CloudStateError('Scheduled Reel time differs from the approved daily slot.')
 return captioner.normalize(plan['caption'],video),'approved_schedule'

def schedule_target(c,db,publish_date,expected_sha256,candidate):
 if os.environ.get('GITHUB_EVENT_NAME')!='workflow_dispatch':raise CloudStateError('Same-day scheduling requires a manual dispatch.')
 now=c.now();target=c.daily_target(now)
 if publish_date!=now.date().isoformat():raise CloudStateError('The scheduled date must be today in Asia/Kolkata.')
 if not 0<(target-now).total_seconds()<=5.5*3600:raise CloudStateError('Scheduling must start within 5.5 hours before the daily slot.')
 if db.used_day(publish_date):raise CloudStateError('Today already has a confirmed Reel.')
 if db.pending():raise CloudStateError('Reconcile pending jobs before starting a scheduled waiter.')
 if not candidate or candidate['sha256']!=expected_sha256:raise CloudStateError('Scheduled video differs from the expected hash.')
 plan=json.loads(db.setting('scheduled_reel:'+publish_date,'{}'))
 if plan.get('sha256')!=expected_sha256 or plan.get('account_id')!=c.account_id or datetime.fromisoformat(plan.get('publishAt','2000-01-01T00:00:00+00:00'))!=target:raise CloudStateError('The durable scheduled Reel record is missing or mismatched.')
 return target

def wait_for_preparation(c,target,sleep=time.sleep):
 while (target-c.now()).total_seconds()>15*60:
  sleep(min(45,(target-c.now()).total_seconds()-15*60))
 if c.now().date()!=target.date() or c.now()>target+timedelta(minutes=c.grace_minutes):raise CloudStateError('The requested scheduled window was missed.')

def wait_for_daily_slot(c,db,candidate,preflight,sleep=time.sleep):
 """Acquire an afternoon runner; do not create media before private preparation."""
 now=c.now();target=c.daily_target(now)
 wait=(target-now).total_seconds()
 if not candidate or db.used_day(now.date().isoformat()) or not 0<wait<=5.5*3600:return False
 report=preflight()
 meta=report.get('meta',{})
 if 'code 190, subcode 463' in str(meta.get('error','')):
  print('::error::Facebook session expired. Reauthorize and renew META_ACCESS_TOKEN locally and in GitHub Actions.',flush=True)
  raise CloudStateError('Facebook session expired (190/463).')
 if meta.get('valid') and any('within seven days' in w for w in meta.get('warnings',[])):
  print('::warning::Meta authorization expires within seven days. Renew META_ACCESS_TOKEN locally and in GitHub Actions.',flush=True)
 if not report.get('meta',{}).get('valid') or not report.get('meta',{}).get('expiration_verified') or report.get('selection_hold'):
  raise CloudStateError('Daily waiter preflight failed; inspect the read-only account/source check.')
 db.set('scheduled_waiter',json.dumps({'status':'WAITING','publishAt':target.isoformat(),'sha256':candidate['sha256'],'run_id':os.environ.get('GITHUB_RUN_ID'),'kind':'daily'}))
 print(json.dumps({'status':f'WAITING_FOR_{c.publish_time.replace(chr(58), chr(95))}_IST','publishAt':target.isoformat(),'private_preparation_at':(target-timedelta(minutes=15)).isoformat(),'meta_mutations':0}),flush=True)
 wait_for_preparation(c,target,sleep=sleep)
 db.set('scheduled_waiter',json.dumps({'status':'PREPARING','publishAt':target.isoformat(),'sha256':candidate['sha256'],'run_id':os.environ.get('GITHUB_RUN_ID'),'kind':'daily'}))
 return True
