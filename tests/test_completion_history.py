"""Completed occurrences must not mutate or replace recurring pending tasks."""
import importlib.util
import ast
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

spec = importlib.util.spec_from_file_location('completion_history', Path(__file__).resolve().parents[1] / 'custom_components/hopla/completion_history.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class CompletionHistoryTests(IsolatedAsyncioTestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1] / 'custom_components/hopla/todo.py'
        tree = ast.parse(source.read_text(encoding='utf-8'))
        base = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'HoplaTodoListBase')
        methods = [node for node in base.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in ('_completed_tasks','todo_items','async_update_todo_item','async_delete_todo_items')]
        for method in methods:
            method.decorator_list = []
        local = ZoneInfo('Europe/Brussels')
        namespace = {"Any": object, "HoplaTask": object, "HoplaApiClient": object, 'datetime':datetime,'TodoItem':lambda **values:SimpleNamespace(**values),'TodoItemStatus':SimpleNamespace(COMPLETED='completed'),
                     'dt_util':SimpleNamespace(now=lambda:datetime(2026,10,13,12,tzinfo=local),as_local=lambda value:value.astimezone(local)),
                     'HomeAssistantError':ValueError,'_LOGGER':SimpleNamespace(debug=lambda *args:None)}
        exec(compile(ast.Module(body=methods,type_ignores=[]),str(source),'exec'),namespace)
        self.methods = namespace

    async def test_native_list_preserves_pending_and_uses_local_day(self):
        records = [dict(uid='history--1',task_id=10,name='Daily task',description='',completed_at='2026-10-12T22:30:00+00:00',completed_by=1),
                   dict(uid='history--2',task_id=10,name='Yesterday',description='',completed_at='2026-10-12T20:30:00+00:00',completed_by=1)]
        task=SimpleNamespace(id=10,name='Daily task',description='',next_due_date=datetime(2026,10,14,tzinfo=timezone.utc),is_active=True)
        entity=SimpleNamespace(coordinator=SimpleNamespace(data=[task],completed_tasks=records),entity_id='todo.tasks',_filter_tasks=lambda tasks:tasks,_apply_due_window=lambda tasks:tasks,get_status=lambda *args:'needs_action')
        entity._completed_tasks=lambda:self.methods['_completed_tasks'](entity)
        items=self.methods['todo_items'](entity)
        self.assertEqual([item.status for item in items],['needs_action','completed'])
        self.assertNotEqual(items[0].uid,items[1].uid)
        entity._member=SimpleNamespace(user_id=2)
        self.assertEqual(entity._completed_tasks(),[])
        entity._member.user_id=1
        self.assertEqual(len(entity._completed_tasks()),2)

    async def test_history_keeps_occurrences_and_original_performer(self):
        task = SimpleNamespace(id=10, name='Daily task', description='', assigned_to=2, labels=[], copy_group='')
        def occurrence(i, status=1):
            return SimpleNamespace(id=i, chore_id=10, status=status, performed_at=datetime(2026,10,13,i,tzinfo=timezone.utc), assigned_to=1, completed_by=1, due_date=None)
        client = SimpleNamespace(async_get_task_history=AsyncMock(return_value=[occurrence(1),occurrence(2),occurrence(2),occurrence(3,2),occurrence(4,6),occurrence(5,3)]), async_get_task_detail=AsyncMock())
        records = await module.async_completed_occurrences(client, [task])
        self.assertEqual([r['uid'] for r in records], ['history--2','history--1'])
        self.assertEqual(records[0]['completed_by'], 1)
        self.assertEqual(task.assigned_to, 2)
        client.async_get_task_detail.assert_not_called()

    async def test_assignees_are_those_who_had_the_task(self):
        def build(strategy, assignee_ids, assigned_to):
            task = SimpleNamespace(id=10, name='T', description='', labels=[], copy_group='', assign_strategy=strategy, assignee_ids=assignee_ids)
            occurrence = SimpleNamespace(id=1, chore_id=10, status=1, performed_at=datetime.now(timezone.utc), assigned_to=assigned_to, completed_by=1, due_date=None)
            return task, SimpleNamespace(async_get_task_history=AsyncMock(return_value=[occurrence]))
        for case, expected in [(('together', [1, 2], 1), [1, 2]), (('round_robin', [1, 2], 2), [2]),
                               (('no_assignee', [], None), []), (('no_assignee', None, 0), [])]:
            task, client = build(*case)
            records = await module.async_completed_occurrences(client, [task])
            self.assertEqual(records[0]['assignees'], expected, case)

    async def test_archived_and_inaccessible_tasks(self):
        history = [SimpleNamespace(id=1,chore_id=10,status=1,performed_at=datetime.now(timezone.utc),assigned_to=1,completed_by=1,due_date=None)]
        client = SimpleNamespace(async_get_task_history=AsyncMock(return_value=history), async_get_task_detail=AsyncMock(return_value=None))
        self.assertEqual(await module.async_completed_occurrences(client, []), [])
        client.async_get_task_detail.return_value = SimpleNamespace(id=10,name='One-off',description=None,labels=[],copy_group='')
        self.assertEqual((await module.async_completed_occurrences(client, []))[0]['name'], 'One-off')
