"""Jedes modul.name, das im Code vorkommt, gibt es im Modul auch (ein ueberschriebenes Modul faellt sonst erst im Lauf auf: die Seite wird dann still nur gesaeubert)"""
import ast,importlib,pathlib,sys
hier=pathlib.Path(__file__).parent;sys.path[:0]=[str(hier),str(hier.parent)]
eigene={p.stem for p in hier.glob('*.py')}|{p.stem for p in hier.parent.glob('*.py')};fehlt=[];zahl=0
for p in sorted(hier.glob('*.py')):
    if p.stem.startswith('test_'):continue
    b=ast.parse(p.read_text('utf-8'));namen={}
    for n in ast.walk(b):
        if isinstance(n,ast.Import):namen.update({(a.asname or a.name):a.name for a in n.names if a.name in eigene})
    belegt={n.id for n in ast.walk(b) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)}|{a.arg for n in ast.walk(b) if isinstance(n,ast.arguments) for a in n.args}
    for n in ast.walk(b):
        if isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name) and n.value.id in namen and n.value.id not in belegt:
            q=(hier/f'{namen[n.value.id]}.py');q=q if q.is_file() else hier.parent/q.name;t=ast.parse(q.read_text('utf-8'));zahl+=1
            da={x.name for x in ast.walk(t) if isinstance(x,(ast.FunctionDef,ast.ClassDef))}|{x.id for x in ast.walk(t) if isinstance(x,ast.Name) and isinstance(x.ctx,ast.Store)}|{(a.asname or a.name).split('.')[0] for x in ast.walk(t) if isinstance(x,(ast.Import,ast.ImportFrom)) for a in x.names}
            if n.attr not in da and not n.attr.startswith('__') and not isinstance(n.ctx,ast.Store):fehlt.append(f'{p.name}:{n.lineno} {n.value.id}.{n.attr}')
print(zahl,'Verweise',fehlt);assert not fehlt and zahl>100;print('ok')
