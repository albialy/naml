"""Synthetic local-only data. Never point NAML_DATA_DIR at production."""
import json
import os
from pathlib import Path
from agent_system.core.database import get_database
from agent_system.core.auth.manager import auth_manager

db=get_database()
user=auth_manager.get_user_by_username('admin')
if db.list_conversations(user.id):
    raise SystemExit('Refusing to seed a non-empty database')
with db.connection(write=True) as conn:
    for i in range(2000):
        uid=user.id if i<1000 else 'other-user'
        cid=f'bench-{i:04}'
        messages=[{'id':f'{cid}-{j}', 'session_id':cid, 'role':'user' if j%2==0 else 'assistant', 'content':('رسالة اختبار الأداء فقط. '*20), 'created_at':'2026-12-01T00:00:00Z'} for j in range(20)]
        data={'conversation_id':cid,'user_id':uid,'title':f'محادثة اختبار {i:04}', 'created_at':f'2026-12-01T00:{i%60:02}:00Z', 'updated_at':f'2026-12-{1+i%7:02}T{i%24:02}:{i%60:02}:00Z','status':'complete','messages':messages,'branch_id':'main','revision':1,'branches':{'main':{'id':'main','label':'المسار الأصلي','messages':messages, 'status':'complete'}}, 'active_session_id':None}
        db._put(conn,'conversation:'+cid,data)
print(json.dumps({'conversations':2000,'per_user':1000,'messages_per_conversation':20}))
