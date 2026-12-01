# Workaround for a Microsoft compiler bug (MSVC 19.52, Visual Studio 14.52 tools): when unordered_dense's mum()
# is inlined into a coroutine, _umul128 returns the wrong high half. The map server then crashes as soon as a
# character logs in (LandSandBoat/server#12012; Microsoft has accepted the bug). The high half is taken from
# __umulh instead. That line only exists in the MSVC branch of the header, so other compilers build the same code.
# Runs as unordered_dense's patch step, in its source folder; running it twice changes nothing.
set(header "include/ankerl/unordered_dense.h")
set(broken "    *a = _umul128(*a, *b, b);")
set(fixed "    auto const high = __umulh(*a, *b);\n    *a = *a * *b;\n    *b = high;")

file(READ "${header}" text)
string(FIND "${text}" "${fixed}" already)
if(NOT already EQUAL -1)
    return()
endif()
string(FIND "${text}" "${broken}" at)
if(at EQUAL -1)
    message(FATAL_ERROR "unordered_dense: the _umul128 line is not where expected; update ext/patches/unordered_dense_umul128.cmake")
endif()
string(REPLACE "${broken}" "${fixed}" text "${text}")
file(WRITE "${header}" "${text}")
