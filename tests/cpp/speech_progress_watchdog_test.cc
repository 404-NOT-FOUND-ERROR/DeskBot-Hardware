#include "speech_progress_watchdog.h"

#include <cassert>

int main() {
    SpeechProgressWatchdog watchdog;
    assert(!watchdog.TakeTimeout(30'000'000));

    watchdog.Start(0);
    watchdog.Mark(20'000'000);
    watchdog.Mark(10'000'000);
    assert(!watchdog.TakeTimeout(49'999'999));
    assert(watchdog.TakeTimeout(50'000'000));
    watchdog.Mark(51'000'000);
    assert(!watchdog.TakeTimeout(90'000'000));

    watchdog.Start(100'000'000);
    watchdog.Clear();
    assert(!watchdog.TakeTimeout(500'000'000));

    watchdog.Start(600'000'000);
    assert(!watchdog.TakeTimeout(599'000'000));
    assert(!watchdog.TakeTimeout(629'999'999));
    assert(watchdog.TakeTimeout(630'000'000));
}
