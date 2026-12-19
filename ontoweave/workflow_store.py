"""Durable proposal versions and explicit human decisions, independent of any UI."""
import json
import re
from uuid import uuid4
from ontoweave.contracts import now
from ontoweave.repository import Repository,connect
from ontoweave.semantic_agent import SemanticContext,encoded
from ontoweave.semantic_models import MappingPlan
from ontoweave.sources import stable_id


class WorkflowStore:
    def __init__(self,root):
        self.root=root.resolve();self.repo=Repository(self.root/'runtime/metadata.sqlite3')
        with connect(self.repo.path) as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS workflow_threads(thread_id TEXT PRIMARY KEY,run_id TEXT NOT NULL UNIQUE REFERENCES runs(run_id),snapshot_id TEXT NOT NULL,status TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS workflow_proposals(thread_id TEXT NOT NULL REFERENCES workflow_threads(thread_id),version INTEGER NOT NULL,
                    content_hash TEXT NOT NULL,plan TEXT NOT NULL,manifest TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(thread_id,version));
                CREATE TABLE IF NOT EXISTS human_decisions(decision_id TEXT PRIMARY KEY,thread_id TEXT NOT NULL,version INTEGER NOT NULL,
                    content_hash TEXT NOT NULL,action TEXT NOT NULL CHECK(action IN ('approve','correct','reject')),reviewer TEXT NOT NULL,
                    correction TEXT,created_at TEXT NOT NULL,FOREIGN KEY(thread_id,version) REFERENCES workflow_proposals(thread_id,version));
                CREATE TABLE IF NOT EXISTS review_applications(decision_id TEXT PRIMARY KEY REFERENCES human_decisions(decision_id),outcome TEXT NOT NULL,applied_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS approved_plan_bindings(thread_id TEXT NOT NULL,version INTEGER NOT NULL,
                    approval_id TEXT NOT NULL REFERENCES human_decisions(decision_id),content_hash TEXT NOT NULL,registry_refs TEXT NOT NULL,
                    PRIMARY KEY(thread_id,version),FOREIGN KEY(thread_id,version) REFERENCES workflow_proposals(thread_id,version));
                CREATE TABLE IF NOT EXISTS workflow_remediations(operation_id TEXT PRIMARY KEY,thread_id TEXT NOT NULL,
                    from_version INTEGER NOT NULL,to_version INTEGER NOT NULL,from_hash TEXT NOT NULL,to_hash TEXT NOT NULL,
                    actor TEXT NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL,
                    FOREIGN KEY(thread_id,from_version) REFERENCES workflow_proposals(thread_id,version),
                    FOREIGN KEY(thread_id,to_version) REFERENCES workflow_proposals(thread_id,version));
            ''')
            for table in ('workflow_proposals','human_decisions','review_applications','approved_plan_bindings','workflow_remediations'):
                for op in ('UPDATE','DELETE'):
                    db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'Review history is immutable'); END")

    @staticmethod
    def thread_id(value):
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',value):raise ValueError('Invalid workflow identifier')
        return value

    def thread(self,thread):
        with connect(self.repo.path) as db:
            row=db.execute('SELECT run_id,snapshot_id,status FROM workflow_threads WHERE thread_id=?',(thread,)).fetchone()
        if not row:raise KeyError('Unknown workflow')
        return dict(thread_id=thread,run_id=row[0],snapshot_id=row[1],status=row[2])

    def set_status(self,thread,status):
        with connect(self.repo.path) as db:db.execute('UPDATE workflow_threads SET status=? WHERE thread_id=?',(status,thread))

    def save_proposal(self,thread,plan,context):
        plan=context.validate(plan);manifest=context.manifest()
        digest=stable_id('proposal',plan.model_dump(),manifest)
        with connect(self.repo.path) as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT version,content_hash FROM workflow_proposals WHERE thread_id=? ORDER BY version DESC LIMIT 1',(thread,)).fetchone()
            if old and old[1]==digest:return old[0]
            version=1 if not old else old[0]+1
            db.execute('INSERT INTO workflow_proposals VALUES (?,?,?,?,?,?)',(thread,version,digest,plan.model_dump_json(),encoded(manifest),now()))
        return version

    def proposal(self,thread,version=None):
        with connect(self.repo.path) as db:
            if version is None:row=db.execute('SELECT version,content_hash,plan,manifest FROM workflow_proposals WHERE thread_id=? ORDER BY version DESC LIMIT 1',(thread,)).fetchone()
            else:row=db.execute('SELECT version,content_hash,plan,manifest FROM workflow_proposals WHERE thread_id=? AND version=?',(thread,version)).fetchone()
        if not row:raise ValueError('No proposal for review')
        plan=MappingPlan.model_validate_json(row[2]);manifest=json.loads(row[3])
        if stable_id('proposal',plan.model_dump(),manifest)!=row[1]:raise ValueError('Proposal content hash mismatch')
        return dict(version=row[0],content_hash=row[1],plan=plan,manifest=manifest)

    def context(self,thread,packet):
        info=self.thread(thread)
        return SemanticContext.from_manifest(self.root,info['run_id'],packet['manifest'])

    def submit_decision(self,thread,version,content_hash,action,reviewer,correction=None):
        if not reviewer.strip() or len(reviewer)>120:raise ValueError('An explicit human reviewer name is required')
        packet=self.proposal(thread)
        if packet['version']!=version or packet['content_hash']!=content_hash:raise ValueError('Stale review version or content hash')
        if self.thread(thread)['status']!='Review Required':raise ValueError('Workflow is not awaiting human review')
        context=self.context(thread,packet);context.validate(packet['plan'])
        if action not in ('approve','correct','reject'):raise ValueError('Invalid human review action')
        if action=='approve' and context.approval_blockers(packet['plan']):
            raise ValueError('Proposal has unresolved source-scope citation blockers; correct or reject it')
        if action=='correct':
            if correction is None:raise ValueError('Correction requires a complete replacement plan')
            correction=context.validate(MappingPlan.model_validate(correction))
            if correction==packet['plan']:raise ValueError('Correction made no change')
        elif correction is not None:raise ValueError('Only correction actions accept replacement plans')
        decision_id='review-'+uuid4().hex
        with connect(self.repo.path) as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM human_decisions WHERE thread_id=? AND version=?',(thread,version)).fetchone():raise ValueError('This proposal version already has a human decision; resume it')
            db.execute('INSERT INTO human_decisions VALUES (?,?,?,?,?,?,?,?)',(decision_id,thread,version,content_hash,action,reviewer,
                correction.model_dump_json() if correction is not None else None,now()))
        return decision_id

    def decision(self,decision_id):
        with connect(self.repo.path) as db:row=db.execute('SELECT thread_id,version,content_hash,action,reviewer,correction,created_at FROM human_decisions WHERE decision_id=?',(decision_id,)).fetchone()
        if not row:raise ValueError('Missing persisted human decision')
        return dict(decision_id=decision_id,thread_id=row[0],version=row[1],content_hash=row[2],action=row[3],reviewer=row[4],
                    correction=json.loads(row[5]) if row[5] else None,review_time=row[6])

    def mark_applied(self,decision_id,outcome):
        with connect(self.repo.path) as db:db.execute('INSERT OR IGNORE INTO review_applications VALUES (?,?,?)',(decision_id,outcome,now()))

    def remediate_exceptions(self,thread,version,content_hash,corrections,quarantine,actor):
        """Technical citation repair/quarantine, explicitly distinct from human approval."""
        if not actor.strip():raise ValueError('A remediation actor is required')
        operation=stable_id('remediation',thread,version,content_hash,corrections,quarantine,actor)
        with connect(self.repo.path) as db:
            prior=db.execute('SELECT to_version FROM workflow_remediations WHERE operation_id=?',(operation,)).fetchone()
        if prior:return self.proposal(thread,prior[0])
        parent=self.proposal(thread)
        if (parent['version'],parent['content_hash'])!=(version,content_hash):raise ValueError('Stale remediation proposal')
        if self.thread(thread)['status']!='Review Required':raise ValueError('Remediation requires pending review')
        context=self.context(thread,parent);plan=parent['plan'].model_copy(deep=True)
        blockers={b['item'] for b in context.approval_blockers(plan)}
        touched=set(corrections)|set(quarantine)
        if not touched or not touched<=blockers or set(corrections)&set(quarantine):raise ValueError('Only blocked exception citations may be remediated once')
        changes=[]
        for item in plan.exceptions:
            if item.key not in touched:continue
            original=item.model_dump()
            if item.key in corrections:
                request=corrections[item.key]
                if set(request)!={'citations','reason'} or not request['reason'].strip():raise ValueError('Correction requires original citations and rationale')
                from ontoweave.semantic_models import PlanException
                replacement=PlanException.model_validate(dict(original,citations=request['citations']))
                if replacement==item:raise ValueError('Citation correction made no change')
                plan.exceptions[plan.exceptions.index(item)]=replacement
                changes.append(dict(key=item.key,action='citation_corrected',original=original,replacement=replacement.model_dump(),reason=request['reason']))
            else:
                if not quarantine[item.key].strip():raise ValueError('Quarantine requires a reason')
                changes.append(dict(key=item.key,action='quarantined',original=original,reason=quarantine[item.key],eligible=False))
        plan.exceptions=[e for e in plan.exceptions if e.key not in quarantine]
        context.validate(plan)
        if any(b['item'] in touched for b in context.approval_blockers(plan)):raise ValueError('Citation correction still fails source-scope validation')
        digest=stable_id('proposal',plan.model_dump(),parent['manifest']);new_version=version+1
        with connect(self.repo.path) as db:
            db.execute('BEGIN IMMEDIATE')
            latest=db.execute('SELECT max(version) FROM workflow_proposals WHERE thread_id=?',(thread,)).fetchone()[0]
            if latest!=version or db.execute('SELECT 1 FROM human_decisions WHERE thread_id=? AND version=?',(thread,version)).fetchone():
                raise ValueError('Proposal changed or already has a human decision')
            db.execute('INSERT INTO workflow_proposals VALUES (?,?,?,?,?,?)',(thread,new_version,digest,plan.model_dump_json(),encoded(parent['manifest']),now()))
            db.execute('INSERT INTO workflow_remediations VALUES (?,?,?,?,?,?,?,?,?)',
                (operation,thread,version,new_version,content_hash,digest,actor,encoded(changes),now()))
        return self.proposal(thread,new_version)

    def remediation_history(self,thread):
        with connect(self.repo.path) as db:
            rows=db.execute('SELECT operation_id,from_version,to_version,from_hash,to_hash,actor,payload,created_at FROM workflow_remediations WHERE thread_id=? ORDER BY to_version',(thread,)).fetchall()
        return [dict(operation_id=r[0],from_version=r[1],to_version=r[2],from_hash=r[3],to_hash=r[4],actor=r[5],changes=json.loads(r[6]),created_at=r[7],approval=False) for r in rows]

    def review_packet(self,thread):
        info=self.thread(thread);packet=self.proposal(thread);context=self.context(thread,packet)
        history=self.remediation_history(thread);quarantined=[];annotations={}
        for revision in history:
            for change in revision['changes']:
                rid=stable_id('KnowledgeException','A05',change['original'])
                annotations[rid]=dict(action=change['action'],proposal_version=revision['to_version'],operation_id=revision['operation_id'])
                if change['action']=='quarantined':quarantined.append(dict(change,operation_id=revision['operation_id'],original_version=revision['from_version']))
        issues=[dict(issue,proposal_remediation=annotations[issue['record_id']]) if issue['record_id'] in annotations else issue for issue in context.bundle['open_issues']]
        return dict(**info,version=packet['version'],content_hash=packet['content_hash'],plan=packet['plan'].model_dump(),
            manifest=packet['manifest'],evidence={a:dict(evidence_id=e['evidence_id'],source_id=e['source_id'],locator=e['locator'],observed_content=e['observed_content']) for a,e in context.evidence.items()},
            unresolved_conflicts=context.bundle['unresolved_conflicts'],open_issues=issues,
            remediation_history=history,quarantined_findings=quarantined,
            approval_blockers=context.approval_blockers(packet['plan']),
            approval_required=True,publication='Not implemented in Stage 3')
