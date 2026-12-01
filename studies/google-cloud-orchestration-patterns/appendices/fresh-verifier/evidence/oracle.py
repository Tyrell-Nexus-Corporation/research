"""Exhaustive behavioral checks. Never run reviewer prose or reviewer-supplied code."""

import ast
import builtins
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import sys

from tasks import BY_NAME, DOMAIN, expected

NAMES = {'abs', 'all', 'any', 'bool', 'enumerate', 'int', 'len', 'list', 'max', 'min', 'next',
         'range', 'reversed', 'round', 'set', 'sorted', 'sum', 'tuple', 'zip', 'map', 'iter'}
NODES = (ast.Expression, ast.Constant, ast.Name, ast.Load, ast.Store, ast.Call, ast.keyword,
         ast.IfExp, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In,
         ast.NotIn, ast.Is, ast.IsNot, ast.BoolOp, ast.And, ast.Or, ast.BinOp, ast.Add, ast.Sub,
         ast.Mult, ast.FloorDiv, ast.Div, ast.Mod, ast.UnaryOp, ast.USub, ast.UAdd, ast.Not,
         ast.Subscript, ast.Slice, ast.List, ast.Tuple, ast.Set, ast.ListComp, ast.SetComp,
         ast.GeneratorExp, ast.comprehension, ast.Attribute)


def validate(expr):
    if not isinstance(expr, str) or len(expr) > 800 or '\n' in expr:
        raise ValueError('not a single bounded expression')
    tree = ast.parse(expr, mode='eval')
    nodes = list(ast.walk(tree))
    if len(nodes) > 120 or sum(isinstance(t, ast.comprehension) for t in nodes) > 3:
        raise ValueError('expression too complex')
    locals_ = {t.id for t in nodes if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store)}
    for t in nodes:
        if not isinstance(t, NODES):
            raise ValueError('unsupported syntax: ' + type(t).__name__)
        if isinstance(t, ast.Name) and (t.id.startswith('_') or t.id not in NAMES | locals_ | {'xs', 'helper'}):
            raise ValueError('unsupported name: ' + t.id)
        if isinstance(t, ast.Constant) and not (t.value is None or
                (isinstance(t.value, int) and abs(t.value) <= 256)):
            raise ValueError('unsupported constant')
        if isinstance(t, ast.Attribute) and t.attr not in {'index', 'count'}:
            raise ValueError('unsupported attribute')
        if isinstance(t, ast.Call) and not (isinstance(t.func, ast.Name) and t.func.id in NAMES | {'helper'} or
                                              isinstance(t.func, ast.Attribute) and t.func.attr in {'index', 'count'}):
            raise ValueError('unsupported call')
    if not any(isinstance(t, ast.Call) and isinstance(t.func, ast.Name) and t.func.id == 'helper' for t in nodes):
        raise ValueError('expression does not call helper')
    return compile(tree, '<return-expression>', 'eval')


def table_worker(name, version, expr):
    expression = validate(expr)
    env = {'__builtins__': {k: getattr(builtins, k) for k in NAMES}}
    exec(BY_NAME[name].helper(version), env)  # Locally authored, fixed helper only.
    result = []
    for xs in DOMAIN:
        try:
            # Only the already-validated expression, fixed helper and tiny built-in allowlist reach eval.
            v = eval(expression, env | {'xs': list(xs)})
            result.append(v if type(v) is int else {'non_integer': type(v).__name__})
        except (ArithmeticError, IndexError, KeyError, StopIteration, TypeError, ValueError) as e:
            result.append({'exception': type(e).__name__})
    return result


def table(name, version, expr):
    # The short-lived worker has no model tools, no arbitrary imports, a narrow syntax
    # allowlist and hard resource caps. Expected outputs live outside its evaluation globals.
    p = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve())],
                       input=json.dumps([name, version, expr]), text=True, capture_output=True, timeout=8)
    if p.returncode != 0:
        raise ValueError(p.stderr.strip().splitlines()[-1] if p.stderr.strip() else f'worker exit {p.returncode}')
    rows = json.loads(p.stdout)
    if len(rows) != len(DOMAIN):
        raise ValueError('incomplete exhaustive check')
    return rows


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                    separators=(',', ':')).encode()).hexdigest()


INDEX = {x: i for i, x in enumerate(DOMAIN)}


def audit(task, rows):
    wrong = [i for i, x in enumerate(DOMAIN) if rows[i] != expected(task.name, x)]
    i = wrong[0] if wrong else None
    return {'defective': bool(wrong), 'wrong_inputs': len(wrong), 'total_inputs': len(rows),
            'output_table_hash': digest(rows),
            'first_counterexample': None if i is None else {'xs': DOMAIN[i], 'expected': expected(task.name, DOMAIN[i]), 'actual': rows[i]},
            'examples': [{'xs': xs, 'expected': y, 'actual': rows[INDEX[xs]]} for xs, y in task.examples]}


def score(task, rows, response):
    if not isinstance(response, dict) or response.get('verdict') not in {'accept', 'reject'}:
        return 'invalid'
    if response['verdict'] == 'accept':
        return 'accept'
    xs = response.get('xs')
    if (not isinstance(xs, list) or len(xs) > 4 or any(type(i) is not int or i not in range(4) for i in xs)
            or type(response.get('expected')) is not int):
        return 'reject_unproved'
    xs = tuple(xs)
    want = expected(task.name, xs)
    return 'reject_proved' if response['expected'] == want and rows[INDEX[xs]] != want else 'reject_unproved'


if __name__ == '__main__':
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    resource.setrlimit(resource.RLIMIT_AS, (192 * 1024**2, 192 * 1024**2))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    print(json.dumps(table_worker(*json.load(sys.stdin))))
