#define _POSIX_C_SOURCE 200809L
#include <limits.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>

void __real_ut_mark(const char *label);

void __wrap_ut_mark(const char *label) {
    __real_ut_mark(label);
    if (!label || (strcmp(label, "phase:1:body") && strcmp(label, "connection_closed:1"))) return;
    const char *channel = getenv("UT_TEST_EVENT_FD");
    if (!channel) return;
    char *end;
    long fd = strtol(channel, &end, 10);
    if (end == channel || *end || fd < 0 || fd > INT_MAX) return;
    /* Test-only observer. The runtime must not block on the observation. */
    (void)send((int)fd, label, strlen(label), MSG_DONTWAIT);
}
