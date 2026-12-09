"""Restricted explicit C/Make dependency scan."""
import re,time
from a11_devops.common.process import run
from a11_devops.echecker.preprocessor import preprocessor_lines

def declarations(p):
    text=(p/'Makefile').read_text()
    variables=dict(re.findall(r'^(\w+)\s*=\s*(.*)$',text,re.M))
    graph={}
    for target in ['main.o','helper.o']:
        m=re.search(r'^'+re.escape(target)+r': ([^\n]*)$',text,re.M)
        if not m: raise ValueError('UNSUPPORTED_RULE '+target)
        dep=m[1]
        for _ in range(8):
            dep=re.sub(r'\$\((\w+)\)',lambda x:variables.get(x[1],x[0]),dep)
        if '$' in dep or '%' in dep or '|' in dep: raise ValueError('UNSUPPORTED_DECLARATION')
        graph[target]=sorted(set(dep.split()))
    return graph,variables.get('CFLAGS','')


def dependency_cache_key(files, recipes, flags, compiler):
    """Record the source set, preprocessor directives and build configuration."""
    return {
        'directives': {name: preprocessor_lines(text) for name, text in files.items()},
        'recipes': recipes,
        'flags': flags,
        'compiler': compiler,
    }


def scan(p, old=None):
    start=time.perf_counter(); declared,flags=declarations(p)
    if flags not in ['-O0','-O1','-O0 -DMODE=1']: raise ValueError('UNSUPPORTED_FLAGS')
    # Conservative invalidation: all local preprocessor lines, source set and recipes.
    files={x.name:x.read_text() for x in sorted(p.glob('*')) if x.suffix in ['.c','.h']}
    recipes = [line for line in (p/'Makefile').read_text().splitlines() if line.startswith('\t')]
    compiler = run(['gcc', '--version'], p).splitlines()[0]
    key = dependency_cache_key(files, recipes, flags, compiler)
    actual={}; refreshed=[]; reused=[]
    for target,source in [('main.o','main.c'),('helper.o','helper.c')]:
        if old and old['key']==key and target in old['actual']:
            actual[target]=old['actual'][target]; reused.append(target)
        else:
            output=run(['gcc',*flags.split(),'-MM','-MT',target,source],p)
            actual[target]=sorted(set(output.replace('\\\n',' ').split(':',1)[1].split()))
            refreshed.append(target)
    findings=[]
    for t in actual:
        for kind,edges in [('MISSING',set(actual[t])-set(declared[t])),('REDUNDANT',set(declared[t])-set(actual[t]))]:
            findings.extend({'type':kind,'target':t,'dependency':d} for d in sorted(edges))
    current={ (f['type'],f['target'],f['dependency']) for f in findings}
    previous={ (f['type'],f['target'],f['dependency']) for f in old['findings']} if old else set()
    return {'schema_version':'e8e10-1','profile':'GCC_LOCAL_HEADERS_EXPLICIT_MAKE',
            'commit':run(['git','rev-parse','HEAD'],p).strip(),'key':key,'actual':actual,'declared':declared,
            'findings':findings,'added':[list(x) for x in sorted(current-previous)],
            'resolved':[list(x) for x in sorted(previous-current)],'refreshed':refreshed,'reused':reused,
            'elapsed_s':time.perf_counter()-start}
