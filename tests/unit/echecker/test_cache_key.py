from a11_devops.echecker.teaching import dependency_cache_key


def key_for(source):
    return dependency_cache_key(
        {"helper.c": source}, ["\tgcc -O0 -c helper.c -o helper.o"], "-O0", "gcc",
    )


def test_body_only_edit_keeps_the_dependency_cache_key():
    before = '#include "old.h"\nint helper(void) { return 1; }\n'
    after = before.replace("return 1", "return 2")
    assert key_for(after) == key_for(before)


def test_header_name_on_a_continuation_line_changes_the_dependency_cache_key():
    before = '#include ' + '\\' + '\n"old.h"\nint helper(void) { return 1; }\n'
    after = before.replace('"old.h"', '"new.h"')
    assert key_for(after) != key_for(before)
