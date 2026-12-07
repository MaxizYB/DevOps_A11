"""Reproducible demonstration and test fixtures, not product analysis."""
from a11_devops.common.process import run,commit

def fixture(p, style='direct'):
    p.mkdir(parents=True)
    (p/'main.c').write_text('#include <stdio.h>\n#include "config.h"\nint helper(void);\nint main(void){printf("%d\\n",VALUE+helper());return 0;}\n')
    (p/'helper.c').write_text('int helper(void){return 0;}\n')
    (p/'config.h').write_text('#define VALUE 1\n')
    (p/'extra.h').write_text('#define EXTRA 0\n')
    (p/'unused.h').write_text('/* unused */\n')
    prefix={'direct':'','macro':'DEPS = main.c unused.h\n','mixed':'HEADERS = unused.h\n'}[style]
    deps={'direct':'main.c unused.h','macro':'$(DEPS)','mixed':'main.c $(HEADERS)'}[style]
    (p/'Makefile').write_text(prefix+'CFLAGS = -O0\napp: main.o helper.o\n\tgcc main.o helper.o -o app\nmain.o: '+deps+'\n\tgcc $(CFLAGS) -c main.c -o main.o\nhelper.o: helper.c\n\tgcc $(CFLAGS) -c helper.c -o helper.o\n.PHONY: clean\nclean:\n\trm -f main.o helper.o app\n')
    run(['git','init','-b','main'],p)
    run(['git','config','user.name','TeachingFixture'],p)
    run(['git','config','user.email','fixture@localhost'],p)
    (p/'.gitignore').write_text('*.o\napp\n')
    commit(p,'C0 baseline')
