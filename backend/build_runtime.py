"""Stage only the Worker's local import closure, excluding tooling and private files."""
import ast
import shutil
from pathlib import Path

def stage(root=None):
    root=Path(root) if root else Path(__file__).resolve().parent
    destination=root/'runtime'
    destination.mkdir(exist_ok=True)
    pending=['worker']; selected=set()
    while pending:
        name=pending.pop()
        if name in selected:continue
        source=root/(name+'.py')
        if not source.is_file():continue
        selected.add(name)
        tree=ast.parse(source.read_text(encoding='utf-8-sig'))
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):
                pending.extend(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node,ast.ImportFrom) and node.module:
                pending.append(node.module.split('.')[0])
    for old in destination.glob('*.py'):
        if old.stem not in selected:old.unlink()
    for name in selected:shutil.copyfile(root/(name+'.py'),destination/(name+'.py'))
    return sorted(selected)

if __name__=='__main__':
    print('Staged runtime modules: '+', '.join(stage()))
