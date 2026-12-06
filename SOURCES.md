# Sources

Every source behind the video and this repository, with an evidence tier.

| Tier | Meaning |
|---|---|
| **T1** | Official Microsoft documentation, vendor specification, or first-party data |
| **T2** | Named author with a verifiable method |
| **T3** | Community report |

Where a source has a known limitation it is stated in the row. Where something is
genuinely unknown, the video and the docs say so instead of guessing.

The tables below are grouped by the grade each source carries in the project's
source list: **A** official documentation or vendor material (T1), **B** a named
third-party author or tool (T2), **C** a community report (T3), **U** this
project's own material: its measurements (**U-primary**, raw files in `results/`)
and local files without independent provenance (**U-provisional**). A suffix
narrows the grade (for example *historical*, or *primary* for source code read at
a pinned commit). The IDs are those of the project's source list; gaps in the
numbering are entries that are not cited publicly (see the note after the tables).

---

## A, 40 sources

| ID | Source | Publisher | Supports | Limitation |
|---|---|---|---|---|
| S01 | [timeBeginPeriod function](https://learn.microsoft.com/en-us/windows/win32/api/timeapi/nf-timeapi-timebeginperiod) | Microsoft Learn | Documented user-mode timer-resolution semantics before and after Windows 10 version 2004; Windows 11 occlusion behavior; matching timeEndPeriod; power/performance cautions. | Documents process-visible guarantees, not every internal hardware interrupt implementation detail. |
| S02 | [timeEndPeriod function](https://learn.microsoft.com/en-us/windows/win32/api/timeapi/nf-timeapi-timeendperiod) | Microsoft Learn | A process must pair each successful timeBeginPeriod call with a matching timeEndPeriod call. | Does not describe undocumented native APIs. |
| S03 | [timeGetDevCaps function](https://learn.microsoft.com/en-us/windows/win32/api/timeapi/nf-timeapi-timegetdevcaps) | Microsoft Learn | Queries multimedia timer capabilities rather than assuming a universal minimum. | Multimedia timer capability API is not identical to every native/kernel timer-resolution path. |
| S04 | [Sleep function](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-sleep) | Microsoft Learn | Sleep duration is resolution-bounded; after the interval the thread is ready, not guaranteed to run immediately; power/scheduler caution. | Simplified API-level description; real wake-up distributions also include scheduling and workload effects. |
| S05 | [CreateWaitableTimerExW function](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createwaitabletimerexw) | Microsoft Learn | CREATE_WAITABLE_TIMER_HIGH_RESOLUTION is available from Windows 10 version 1803 for time-critical short expirations. | Does not imply zero jitter or immediate execution after signaling. |
| S06 | [SetWaitableTimerEx function](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-setwaitabletimerex) | Microsoft Learn | Waitable-timer semantics and tolerable-delay/coalescing behavior. | Not a direct performance or gaming-benefit claim. |
| S07 | [SetProcessInformation function - ProcessPowerThrottling](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessinformation) | Microsoft Learn | PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION behavior and Windows 11 occlusion/minimization policy. | Controls whether a process request is ignored; does not prove application performance gains. |
| S08 | [Acquiring high-resolution time stamps](https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps) | Microsoft Learn | QPC selection, boot-fixed QPF, cross-processor consistency, resolution/access-time caveats, and warning not to assume a fixed frequency. | About measurement timestamps, not wake-up timer policy. |
| S09 | [QueryPerformanceCounter function](https://learn.microsoft.com/en-us/windows/win32/api/profileapi/nf-profileapi-queryperformancecounter) | Microsoft Learn | High-resolution interval measurement API. | A high-resolution counter does not make Sleep or timer expirations high resolution. |
| S10 | [QueryPerformanceFrequency function](https://learn.microsoft.com/en-us/windows/win32/api/profileapi/nf-profileapi-queryperformancefrequency) | Microsoft Learn | QPF is fixed at boot but its value must be queried; not universally 10 MHz. | Counter frequency is not timer-resolution frequency. |
| S11 | [ExQueryTimerResolution function](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-exquerytimerresolution) | Microsoft Learn | Supported minimum, maximum, and current system-clock timer intervals are queryable and platform-dependent. | Kernel-mode API; native user-mode APIs remain undocumented. |
| S12 | [ExSetTimerResolution function](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-exsettimerresolution) | Microsoft Learn | Changes system clock interrupt frequency, clamps unsupported requests, is reference-counted in practice, requires restoration, and carries power risk. | Driver-level semantics must not be projected uncritically onto all user-mode behavior after Windows 10 version 2004. |
| S13 | [High-Resolution Timers](https://learn.microsoft.com/en-us/windows-hardware/drivers/kernel/high-resolution-timers) | Microsoft Learn | High-resolution timers can let Windows run the clock at a high rate only when needed; ExSetTimerResolution can force continuous high-rate operation. | Driver-focused; exact implementation and energy effect are system-dependent. |
| S14 | [Timer Accuracy](https://learn.microsoft.com/en-us/windows-hardware/drivers/kernel/timer-accuracy) | Microsoft Learn | Timer expiration accuracy is distinct from immediate thread execution and from timestamp counter resolution. | Driver-level framing. |
| S15 | [PwrTest Timer Scenario](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/pwrtest-timer-scenario) | Microsoft Learn | Logs timer-resolution changes and requesters, including NtSetTimerResolution and ExSetTimerResolution events. | Requires WDK tooling and does not alone measure user-visible latency. |
| S16 | [Results for the Idle Energy Efficiency Assessment](https://learn.microsoft.com/en-us/windows-hardware/test/assessments/results-for-the-idle-energy-efficiency-assessment) | Microsoft Learn | In that assessment context, shortening 15.6 ms to 1 ms drains battery at least 20 percent faster; timer period and hardware maximum are recorded. | Assessment-specific, not a universal wattage or percentage for every PC/workload. |
| S17 | [BCDEdit /set](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/bcdedit--set) | Microsoft Learn | useplatformtick and disabledynamictick are documented as debugging options; boot changes require restart. | Does not establish gaming benefits; useplatformclock has narrow diagnostic uses. |
| S32 | [QueryInterruptTimePrecise function](https://learn.microsoft.com/en-us/windows/win32/api/realtimeapiset/nf-realtimeapiset-queryinterrupttimeprecise) | Microsoft Learn | Precise interrupt-time timestamp API and distinction from timer expiration policy. | Timestamp precision is not timer resolution. |
| S33 | [QueryUnbiasedInterruptTimePrecise function](https://learn.microsoft.com/en-us/windows/win32/api/realtimeapiset/nf-realtimeapiset-queryunbiasedinterrupttimeprecise) | Microsoft Learn | High-precision active-time measurement excluding sleep/hibernate. | Not a scheduling or input-latency guarantee. |
| S34 | [Multimedia Timer Functions](https://learn.microsoft.com/en-us/windows/win32/multimedia/multimedia-timer-functions) | Microsoft Learn | Context for legacy multimedia timer APIs. | Legacy API family; prefer modern timer facilities where appropriate. |
| S44 | [Using Nt and Zw Versions of the Native System Services Routines](https://learn.microsoft.com/en-us/windows-hardware/drivers/kernel/using-nt-and-zw-versions-of-the-native-system-services-routines) | Microsoft Learn | For user-mode system calls, Nt and Zw variants behave identically and are serviced by the same kernel-mode routine. | General native-service rule; NtSetTimerResolution itself remains an undocumented user-mode API. |
| S45 | [Windows kernel DDI overview - Zw/Nt user-mode support boundary](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/_kernel/) | Microsoft Learn | Calling ZwXxx from user mode is not supported; native applications should use the NtXxx equivalent. | Supportability statement, not evidence that current Zw exports fail. |
| S49 | [timeGetTime function](https://learn.microsoft.com/en-us/windows/win32/api/timeapi/nf-timeapi-timegettime) | Microsoft Learn | timeGetTime returns elapsed system time as a DWORD in milliseconds; timeBeginPeriod/timeEndPeriod can improve its precision; QPC is recommended for short high-resolution intervals. | Does not document every internal shared-counter or timer-interrupt implementation detail. |
| S53 | [Context Switches](https://learn.microsoft.com/en-us/windows/win32/procthread/context-switches) | Microsoft Learn | Common context-switch causes include time-slice expiration, a higher-priority thread becoming ready, and a running thread entering a wait. | High-level scheduler model; does not quantify a game-specific cost. |
| S54 | [Scheduling Priorities](https://learn.microsoft.com/en-us/windows/win32/procthread/scheduling-priorities) | Microsoft Learn | Windows is priority-based and preemptive; higher-priority ready threads preempt lower-priority threads; busy loops are not generally preferred to blocking waits. | Does not establish the optimum priority or wait strategy for a specific game. |
| S55 | [KeQueryTimeIncrement function](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-kequerytimeincrement) | Microsoft Learn | The time increment is fixed at boot and does not change while the computer is running. | Other Microsoft pages tell callers to use it to find the current tick: the documentation contradicts itself. |
| S56 | [KeQuerySystemTimePrecise function](https://learn.microsoft.com/windows-hardware/drivers/ddi/wdm/nf-wdm-kequerysystemtimeprecise) | Microsoft Learn | One of four pages stating the system clock tick range of 500 microseconds to 15.625 milliseconds. | Two of the four pages use the 500-microsecond wording, two give 0.5 milliseconds. |
| S57 | [KeQueryInterruptTimePrecise function](https://learn.microsoft.com/windows-hardware/drivers/ddi/wdm/nf-wdm-kequeryinterrupttimeprecise) | Microsoft Learn | One of four pages stating the system clock tick range. | Same wording caveat as S56. |
| S58 | [GetSystemTimeAdjustment function](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getsystemtimeadjustment) | Microsoft Learn | The function ClockRes is documented to read. | Does not carry the independence sentence, which is on SetSystemTimeAdjustment. On build 26300.9457 its increment stayed at 156250 while 5000 was granted (S89). |
| S59 | [SetSystemTimeAdjustment function](https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-setsystemtimeadjustment) | Microsoft Learn | The time increment is completely independent of the system internal clock interrupt resolution at any given time. | - |
| S60 | [ClockRes v2.1](https://learn.microsoft.com/en-us/sysinternals/downloads/clockres) | Microsoft Sysinternals | States that ClockRes reads GetSystemTimeAdjustment. | The three values it prints map onto NtQueryTimerResolution instead. Not yet measured on the video's machine: the first run captured the licence prompt, not a reading (S89). |
| S61 | [Timer Resolution (Multimedia Timers)](https://learn.microsoft.com/en-us/windows/win32/multimedia/timer-resolution) | Microsoft Learn | Legacy banner: the multimedia timer functions are superseded by the Multimedia Class Scheduler Service. | - |
| S62 | [Multimedia Class Scheduler Service](https://learn.microsoft.com/en-us/windows/win32/procthread/multimedia-class-scheduler-service) | Microsoft Learn | Clock Rate guarantee removed in Windows 7; GPU Priority and SFIO Priority not used. | - |
| S63 | [SetTimer function](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-settimer) | Microsoft Learn | USER_TIMER_MINIMUM (10 ms) floor for SetTimer and WM_TIMER. | - |
| S64 | [SetCoalescableTimer and KeSetCoalescableTimer](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setcoalescabletimer) ([also](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-kesetcoalescabletimer)) | Microsoft Learn | Per-timer, opt-in coalescing, chosen by the code that creates the timer. | - |
| S65 | [Low Latency Audio](https://learn.microsoft.com/en-us/windows-hardware/drivers/audio/low-latency-audio) | Microsoft Learn | Audio engine latency reduced to 1.3 ms in Windows 10; low latency means higher power consumption. | Does not mention timer resolution; the mechanism is buffer-completion notification. |
| S67 | [Interrupt Time](https://learn.microsoft.com/en-us/windows/win32/sysinfo/interrupt-time) | Microsoft Learn | Background reading on interrupt time. | - |
| S70 | [List of WPA graphs](https://learn.microsoft.com/en-us/windows-hardware/test/wpt/list-of-wpa-graphs) | Microsoft Learn | The official list of WPA graphs has no Timer Resolution graph. | The WPA used for the video (11.7.383.39833) does show a Timer Resolution graph under Power (checked), in whole microseconds; other WPA versions may differ. The events behind it are documented in S101 and S102 and can be read in Generic Events (S24). |
| S83 | [IA-PC HPET specification 1.0a](https://www.intel.com/content/dam/www/public/us/en/documents/technical-specifications/software-developers-hpet-spec-1-0a.pdf) | Intel | HPET minimum counter frequency 10 MHz. | - |
| S93 | [powercfg command-line options](https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/powercfg-command-line-options) | Microsoft Learn | powercfg options, including /energy, whose report lists outstanding timer resolution requests. | The /energy report needs an elevated prompt and is a snapshot, not a rate. |

## A-, 6 sources

| ID | Source | Publisher | Supports | Limitation |
|---|---|---|---|---|
| S18 | [PresentMon repository](https://github.com/GameTechDev/PresentMon) | GameTechDev / Intel contributors | Frame timing, CPU/GPU/display timing and latency capture scope. | Not inherently a physical input-to-photon instrument. |
| S19 | [PresentMon Console Application documentation](https://github.com/GameTechDev/PresentMon/blob/main/README-ConsoleApplication.md) | GameTechDev | Hardware measurements require LMT/PCAT; app and PC latency require explicit instrumentation/providers. | Metric availability and names vary by version and hardware. Pin exact version. |
| S21 | [High-Resolution Timers on Windows](https://devblogs.microsoft.com/go/high-resolution-timers-windows/) | Microsoft for Go Developers | Go 1.23 adopted high-resolution waitable timers, improving Go timer resolution from about 15.6 ms to about 0.5 ms in supported Windows versions. | Go runtime case study; not evidence that globally forcing timer resolution improves games. |
| S22 | [Go package time - Timer Resolution](https://pkg.go.dev/time) | Go project | Current Go timer-resolution statement and platform dependence. | Runtime-specific. |
| S31 | [Windows Internals, Part 1 and Part 2](https://learn.microsoft.com/en-us/sysinternals/resources/windows-internals) | Microsoft Press | Conceptual separation of timers, clocks, scheduler, interrupts, and kernel mechanisms. | Edition/build coverage varies; implementation details can change. |
| S86 | [Gleixner and Niehaus, Hrtimers and Beyond (OLS 2006)](https://www.kernel.org/doc/ols/2006/ols2006v1-pages-333-346.pdf) | Ottawa Linux Symposium | Background reading: tickless and high-resolution timer design. | Linux, not Windows. |

## A-historical, 3 sources

| ID | Source | Publisher | Supports | Limitation |
|---|---|---|---|---|
| S30 | [Timers, Timer Resolution, and Development of Efficient Code](https://download.microsoft.com/download/3/0/2/3027d574-c433-412a-a8b6-5e0a75d5b237/timer-resolution.docx) | Microsoft | Historical Windows 7/Server 2008 R2 timer and energy-efficiency guidance. | Historical only; figures and implementation assumptions must not be presented as current universal behavior. |
| S66 | [Windows Timer Coalescing (timercoal.docx)](https://download.microsoft.com/download/9/c/5/9c5b2167-8017-4bae-9fde-d599bac8184a/timercoal.docx) | Microsoft | Tolerance of at least 32 ms, preferably 50 ms, in multiples of 50 ms. | Historical. |
| S71 | Windows Research Kernel v1.2, `base/ntos/ke/miscc.c` (licensed source, no public link) | Microsoft (academic licence) | In that historical kernel, KeSetTimeIncrement clamps with max(MinimumIncrement, 10*1000). | Historical only: KeSetTimeIncrement does not exist in builds 19045.6466 or 26100.8737, where the floor is the constant 0x1388 in KiSetupTimeIncrement. Not verifiable from a link. |

## A-primary, 4 sources

| ID | Source | Publisher | Supports | Limitation |
|---|---|---|---|---|
| S47 | [ZwTimerResolution MIT License](https://github.com/LuSlower/ZwTimerResolution/blob/20029d4a41247aa591067bbd9e467aa014e84187/LICENSE) | LuSlower / GitHub | Source reuse and review are permitted under MIT terms. | License provides no warranty or performance validation. |
| S50 | [Quake III Arena win_shared.c - Sys_Milliseconds](https://github.com/id-Software/Quake-III-Arena/blob/dbe4ddb10315479fc00086f08e25d968b4b43c49/code/win32/win_shared.c) | id Software / GitHub | The original Windows Sys_Milliseconds implementation calls timeGetTime and returns elapsed integer milliseconds. | Quake III Arena source; cannot be assumed identical to a particular Quake Live binary. |
| S51 | [Quake III Arena win_main.c - timer request lifetime](https://github.com/id-Software/Quake-III-Arena/blob/dbe4ddb10315479fc00086f08e25d968b4b43c49/code/win32/win_main.c) | id Software / GitHub | Sys_Init calls timeBeginPeriod(1); quit and error paths call timeEndPeriod(1). | Documents original Quake III Windows behavior, not every later engine fork/build. |
| S52 | [Quake III Arena common.c - Com_Frame cap loop](https://github.com/id-Software/Quake-III-Arena/blob/dbe4ddb10315479fc00086f08e25d968b4b43c49/code/qcommon/common.c) | id Software / GitHub | Com_Frame computes integer minMsec = 1000 / com_maxfps and busy-loops through Com_EventLoop until elapsed time reaches the threshold. | No com_idleSleep/Sleep path is present in the reviewed source; Quake Live-specific behavior needs separate evidence. |

## B, 20 sources

| ID | Source | Publisher | Supports | Limitation |
|---|---|---|---|---|
| S20 | [PresentMon issue 60 - input lag parameter](https://github.com/GameTechDev/PresentMon/issues/60) | GameTechDev issue tracker | PresentMon does not directly know user input-to-display latency without input tracking/instrumentation. | Issue-thread evidence, not formal API documentation; newer versions add instrumented/hardware paths. |
| S23 | [Windows Timer Resolution: The Great Rule Change](https://randomascii.wordpress.com/2020/10/04/windows-timer-resolution-the-great-rule-change/) | Bruce Dawson / Random ASCII | Firsthand tests of Windows 10 version 2004 scheduler/process behavior and evidence that physical/global activity may still change. | Specific test systems/builds; not an official contract or universal implementation proof. |
| S24 | [Windows Timer Resolution: Megawatts Wasted](https://randomascii.wordpress.com/2013/07/08/windows-timer-resolution-megawatts-wasted/) | Bruce Dawson / Random ASCII | Historical measurement and explanation of power/CPU costs of high timer rates. | Older Windows/hardware; exact costs are not transferable. |
| S25 | [PC-Tuning research - Timer Resolution sections](https://github.com/valleyofdoom/PC-Tuning/blob/main/docs/research.md) | valleyofdoom | Reproducible selected-system Sleep(1) observations, including 0.5068 ms vs 0.4992 ms granted intervals and Windows 11 occlusion tests. | Non-randomized, small samples, no causal mechanism proof, no game-performance validation, methodology limitations. |
| S26 | [TimerResolution repository](https://github.com/valleyofdoom/TimerResolution) | valleyofdoom | Source code for querying/requesting native resolution and measuring Sleep; `MeasureSleep` and `micro-adjust-benchmark.ps1`. | Uses undocumented NtSetTimerResolution; helper methodology and persistent-use recommendations require independent review. GPL-3.0: its tools are linked from this repository, not included. |
| S29 | [WinObjEx64](https://github.com/hfiref0x/WinObjEx64) | hfiref0x | Independent inspection support, including a CmControlVector viewer in current versions. | Observation tool; does not validate tweak safety or performance benefit. |
| S46 | [NtSetTimerResolution and NtQueryTimerResolution signatures](https://ntdoc.m417z.com/ntsettimerresolution) | NtDoc / System Informer phnt headers | Desired values and returned actual/current values are expressed in 100-ns units; query returns platform range/current state. | Community-maintained native API documentation, not a Microsoft public application contract. |
| S68 | [Sleep Variation Investigated](https://randomascii.wordpress.com/2013/04/02/sleep-variation-investigated/) | Bruce Dawson / Random ASCII | Background reading on Sleep() variation. | Older Windows and hardware. |
| S69 | [Setting timer coalescing in Windows 11 (Microsoft Q&A)](https://learn.microsoft.com/en-au/answers/questions/5945802/setting-timer-coalescing-windows-11) | Microsoft Q&A | No documented system-wide timer coalescing switch. | Moderator answer, not API documentation. |
| S72 | [ReactOS sources: ex/time.c, ke/clock.c, hal rtctimer.c](https://doxygen.reactos.org/df/d59/ntoskrnl_2ex_2time_8c_source.html) ([also](https://doxygen.reactos.org/d0/db9/ntoskrnl_2ke_2clock_8c_source.html)) ([also](https://doxygen.reactos.org/df/d96/rtctimer_8c.html)) | ReactOS project | RTC rate table: rate 5 = 2048 Hz, 4882.8125 hundred-ns. | Clean-room reimplementation, not Windows: a strong indication, not proof. |
| S73 | [Windows system timer granularity](https://carpediemsystems.co.uk/2019/07/18/windows-system-timer-granularity/) | Carpe Diem Systems | NtQueryTimerResolution readback of 00:00:00.0005000 on a Windows 10 virtual machine. | Single virtual machine. |
| S74 | [Windows-Dev-Performance issue 115](https://github.com/microsoft/Windows-Dev-Performance/issues/115) | Microsoft GitHub issue tracker | Microsoft's undocumented-and-unsupported statement; a useplatformtick datapoint by one user. | Issue thread, single-user observation. |
| S81 | [Windows high-resolution timers](https://www.siliceum.com/en/blog/post/windows-high-resolution-timers/) | Clement Gregoire / siliceum | The earliest public observation of granted-value quantization we located (26 June 2025), before this project. | - |
| S82 | [eventtimers(4)](https://man.freebsd.org/cgi/man.cgi?query=eventtimers&sektion=4) | FreeBSD manual | HPET rated 550 against LAPIC 400 as an event timer; a flag for timers that may stop in CPU sleep states. | FreeBSD, not Windows. |
| S84 | [Windows Kernel Programming, 2nd edition](https://leanpub.com/windowskernelprogrammingsecondedition) | Pavel Yosifovich | Background reading. | Edition-dependent. |
| S85 | [_KTIMER_TABLE, Windows 11 24H2](https://www.vergiliusproject.com/kernels/x64/windows-11/24h2/_KTIMER_TABLE) | Vergilius Project | Background reading: the timer table type. | Types only, per build; the 24H2 page, not build 26300. |
| S94 | [UIforETW](https://github.com/google/UIforETW) | Google (Bruce Dawson) / GitHub | Bruce Dawson's ETW tracing front-end, the instrument behind his measured claims. | A tool, not evidence by itself. |
| S95 | [HAL_PLATFORM_TIMER_SOURCE](https://www.geoffchappell.com/studies/windows/km/ntoskrnl/inc/ntos/hal/hal_platform_timer_source.htm) | Geoff Chappell | The HAL's internal enumeration of platform timer sources. | Reverse engineered, not Microsoft documentation; build coverage as stated on the page. |
| S96 | [NtQueryTimerResolution articles (usleep.md)](https://github.com/armaber/articles/blob/main/NtQueryTimerResolution/usleep.md) | armaber / GitHub | Disassembly and kernel-debugger reads of KeMaximumIncrement, KeMinimumIncrement and KeTimeIncrement: 156250 and 5000 on three machines. | Machines and builds as published by the author. |
| S97 | [Microsecond Resolution Time Services for Windows](http://www.windowstimestamp.com/MicrosecondResolutionTimeServicesForWindows.pdf) | Arno Lentfer / windowstimestamp.com | NtSetTimerResolution semantics, when Sleep() returns, and non-round platform values such as 10032 and 100144. | Older Windows versions and platforms. |

## B+, 3 sources

| ID | Source | Publisher | Supports | Limitation |
|---|---|---|---|---|
| S27 | [Windows Early Boot Configuration: CmControlVector](https://insinuator.net/2026/04/windows-early-boot-configuration-the-cmcontrolvector-and-pspsystemmitigationoptions/) | ERNW / Insinuator | CmControlVector is processed during Phase 0; structure fields; 563 entries on the analyzed Windows 11 LTSC 24H2 kernel; extractor and data released. | Build-specific reverse engineering; entry existence/xrefs do not prove accepted values, type width, safety, or performance effect. |
| S28 | [CmControlVector extractor (extractBootValues.py)](https://github.com/ernw/insinuator-snippets/blob/master/CmControlVector/extractBootValues.py) | ERNW / GitHub (insinuator-snippets) | The IDA script ERNW used to extract the table (S27); the data it produced is S98. | Must record exact kernel/PDB identity; extractor display value is not automatically a complete type/semantics proof. |
| S98 | [CmControlVector data (CmControlVectorData.json)](https://github.com/ernw/insinuator-snippets/tree/master/CmControlVector) | ERNW / GitHub (insinuator-snippets) | The 563-entry PDB-derived CmControlVector dump of Windows 11 LTSC 24H2 (see S27 and Primary datasets below). Linked, not copied. | Windows 11 LTSC 24H2 only, not build 26300.9457; checked, 563 entries. |

## B-primary, 8 sources

| ID | Source | Publisher | Supports | Limitation |
|---|---|---|---|---|
| S38 | [ZwTimerResolution repository and README snapshot](https://github.com/LuSlower/ZwTimerResolution) | LuSlower / GitHub | Repository purpose, CLI/GUI claims, README example at 5060 hns, GlobalTimerResolutionRequests instruction, attribution to valleyofdoom, and current source tree. | Repository claims are not independent validation; README terminology and resource claims require source-code and measurement review. |
| S39 | [ZwTimerResolution CLI implementation - zwtimer.c](https://github.com/LuSlower/ZwTimerResolution/blob/20029d4a41247aa591067bbd9e467aa014e84187/zwtimer/zwtimer.c) | LuSlower / GitHub | Raw hns parsing, ZwSetTimerResolution call, returned-value print, indefinite request lifetime, query/test commands, priorities, and stop behavior. | Unchecked NTSTATUS, weak validation, and possible executable-name mismatch; source path does not establish behavior of an unknown binary. |
| S40 | [ZwTimerResolution CLI declarations and Sleep test - zwtimer.h](https://github.com/LuSlower/ZwTimerResolution/blob/20029d4a41247aa591067bbd9e467aa014e84187/zwtimer/zwtimer.h) | LuSlower / GitHub | Zw native declarations, QPC/Sleep(1) measurement, REALTIME/TIME_CRITICAL priority, and ProcessPowerThrottling override. | Native APIs are not documented public Win32 contracts; synthetic priority state is not representative application evidence. |
| S41 | [ZwTimerResolution GUI implementation](https://github.com/LuSlower/ZwTimerResolution/tree/20029d4a41247aa591067bbd9e467aa014e84187/ZwTimerGui) | LuSlower / GitHub | Custom raw requests, startup persistence, query display, unset path, and ProcessPowerThrottling override. | Unchecked statuses and buffer-size defects; GUI behavior does not validate performance benefit. |
| S42 | [ZwTimerResolution SleepTester implementation](https://github.com/LuSlower/ZwTimerResolution/blob/20029d4a41247aa591067bbd9e467aa014e84187/SleepTester/SleepTester.cs) | LuSlower / GitHub | Sequential value sweep, separate request/test processes, CPU-stress mode, parser, aggregate calculations, process termination, and output format. | Synthetic only; requester/observer separation, no randomization/boot replication, culture sensitivity, process-control issues, and invalid tail-metric semantics. |
| S43 | [Improved Data parsing commit](https://github.com/LuSlower/ZwTimerResolution/commit/20029d4a41247aa591067bbd9e467aa014e84187) | LuSlower / GitHub | Documents the change from avg-only parsing to generic decimal parsing and addition of derived stdev/1% low metrics. | Diff plus current CLI format establishes a parsing defect, but no new runtime output was executed in this audit. |
| S79 | [timermicroadjust.txt (GamingPCSetup)](https://github.com/djdallmann/GamingPCSetup) `CONTENT/RESEARCH/FINDINGS/timermicroadjust.txt` | djdallmann / GitHub | 1001 requested-to-granted pairs, 5000 to 6000 hundred-ns; the granting rule was fitted on it; copied into `data/` under its MIT licence. | One machine, unknown build, CPU and harness. |
| S100 | [GamingMinimal.ps1 header (GamingPCSetup)](https://github.com/djdallmann/GamingPCSetup/blob/master/CONTENT/DOCS/PSDSC/GamingMinimal.ps1) | djdallmann / GitHub | Line 11, `Author: DDallmann (Alias Timecard, TC!)`, in the repository since at least commit f624a79 (December 2020). With S99, Timecard is djdallmann. | Self-declared alias in the author's own repository. |

## C, 7 sources

| ID | Source | Publisher | Supports | Limitation |
|---|---|---|---|---|
| S75 | [windows11-scripts, EnableSerializeTimerExpiration.bat](https://github.com/shoober420/windows11-scripts/blob/main/EnableSerializeTimerExpiration.bat) | shoober420 / GitHub | Prior art for SerializeTimerExpiration; documents three states, of which the community promotes 2. | Community script, no measurement. |
| S76 | [Windows 11 lying to games](https://williamsmale.com/blog/tech/windows-11-lying-to-games/) | williamsmale.com | powercfg /energy shows the raw requested period. | - |
| S78 | [Micro adjusting timer resolution experiment (thread 1743018)](https://overclock.net/threads/micro-adjusting-timer-resolution-experiment.1743018/) | Overclock.net, user Timecard (djdallmann) | Where the 1001-point dataset was first posted (February 2020); its author noticed the 5013 quirk, proposed and disclaimed a CPU-frequency cause, and said he does not use micro-adjusted values. | Forum posts, read in full. Timecard is djdallmann's alias (S99, S100). |
| S80 | [NtSetTimerResolution lowering past 0.5 (thread 431973)](https://forums.guru3d.com/threads/ntsettimerresolution-lowering-past-0-5.431973/) | guru3D forums | A report of 0.482 to 0.488 ms with HPET disabled in firmware, converging with RTC rate 5. | Forum report without a screenshot: converging evidence, not proof. |
| S99 | [Research on Multimedia Class Scheduler Service (MMCSS) (thread 1774590)](https://www.overclock.net/threads/research-on-multimedia-class-scheduler-service-mmcss.1774590/) | Overclock.net, user Timecard (djdallmann) | Timecard calls `github.com/djdallmann/GamingPCSetup` "my Github" (November 2020) and later says he restructured it (October 2021); his profile signature is the same link. | Forum self-statement, read. |
| S101 | [Microsoft-Windows-Kernel-Power manifest, Windows 10 17134](https://github.com/repnz/etw-providers-docs/blob/master/Manifests-Win10-17134/Microsoft-Windows-Kernel-Power.xml) | repnz / GitHub (etw-providers-docs) | Event IDs and fields of the timer-resolution events: 63 `SystemTimeResolutionChange` (`RequestedResolution`, `Pid`, `AppName`), 96 rundown with current, minimum and maximum period, 97, 98, 110; keyword `po:Diagnostic` (0x4). | A dump of build 17134, before the 2004 change; fields can differ on newer builds (`wevtutil gp Microsoft-Windows-Kernel-Power /ge:true /gm:true` prints the local manifest). |
| S102 | [Handy issue 2162](https://github.com/cjpais/Handy/issues/2162) | cjpais/Handy / GitHub | A 2026 Windows 11 trace still logs `SystemTimeResolutionChange`, with `RequestedResolution` and `RequestIgnored` fields. | Third-party bug report; Windows build not stated. |

## U-primary, 6 sources

| ID | Source | Publisher | Supports | Limitation |
|---|---|---|---|---|
| S87 | Live kernel dump readout, `results/i5-10400F_26300.9457_VBSon/stage1/windbg.txt` (this repository) | Alchemy Tweaks (own measurement) | KeMinimumIncrement 5000, KeMaximumIncrement 156250, KiSerializeTimerExpiration 1 with the registry value absent, KiGlobalTimerResolutionRequests 0, per-CPU clock tick scheduling 1, and a clock-timer counter field of 10,000,000 Hz, on build 26300.9457. | One machine, one boot. The dump itself stays private; only the text readout is published. |
| S88 | Clamp probe, lattice and hold probes, `results/i5-10400F_26300.9457_VBSon/sweep/` (this repository) | Alchemy Tweaks (own measurement) | Eleven requests from 1 to 5000 hundred-ns all returned 5000; every request from 5000 to 6000 was granted as requested (1001 of 1001); hold probes; powercfg /energy at idle. | One machine (build 26300.9457, VBS on). A 100 ns lattice is consistent with the granting rule but cannot test it. |
| S89 | Instrument check, `results/i5-10400F_26300.9457_VBSon/instrument/` (this repository) | Alchemy Tweaks (own measurement) | NtQueryTimerResolution and GetSystemTimeAdjustment before, during and after a 5000 hold. | The ClockRes column holds the Sysinternals licence prompt, not a reading: ClockRes was not measured in this run. |
| S90 | Quarantine probe, `results/i5-10400F_26300.9457_VBSon/quarantine/` (this repository) | Alchemy Tweaks (own measurement) | With a quarantined process as the only requester of 5000, the global value read 156250, in 3 of 3 repeats; lifting the quarantine brought 5000 back. | The value only: interrupt rate, power and the effect on a game were not measured. |
| S91 | Sleep(1) precision sweep and community script run, `results/i5-10400F_26300.9457_VBSon/precision/` (this repository) | Alchemy Tweaks (own measurement) | The community script read about 14.4 ms at every value without GlobalTimerResolutionRequests; the Sleep(1) sweep from 0.499 to 0.524 ms put the edge at 0.5118 ms and picked 0.5146 ms by a rule declared beforehand. | Prime95 only, which is the best case; idle, game, and the community script with the registry value set, are still to run. |
| S92 | Frozen benchmark protocol, `benchmark/protocol.json` (this repository) | Alchemy Tweaks (own protocol) | Primary endpoint, comparisons, smallest effect of interest, estimand and seed, frozen before the first benchmark boot; SHA-256 in `benchmark/protocol_hash.txt`. | Design only: no benchmark result exists yet. |

## U-provisional, 1 source

| ID | Source | Publisher | Supports | Limitation |
|---|---|---|---|---|
| S36 | `tools/timer_resolution_model.py` (this repository) | Alchemy Tweaks (analysis script) | Shows an illustrative ceil/quantization relationship for selected Sleep(1) observations. | Numerical fit does not prove Windows mechanism, branch logic, or gaming benefit. |

IDs not listed above: S37 was a local archive of the original research files and no
longer exists; S48, an unattributed 51-page compilation titled "Windows Gaming
Performance Deep Dive", was checked claim by claim and rejected as a source, so it is
neither cited nor redistributed; S77, a forum thread that could not be read
(HTTP 403), is not cited; S35, this project's own table derived from S98, is not
published because S98 carries no licence: use S98 directly.

---

## Primary datasets

| File | Origin | Terms |
|---|---|---|
| `data/timermicroadjust.txt` | `CONTENT/RESEARCH/FINDINGS/timermicroadjust.txt` in djdallmann's GamingPCSetup repository (S79), byte for byte (SHA-256 `5ab34b2b2563e3f5df97f8a7600791c02e8a86bdeaa21ff74794a19d47d6e4e5`). djdallmann first posted the data on Overclock.net in February 2020 as Timecard (S78, S99, S100) | MIT, Copyright (c) 2025 djdallmann. The copyright and permission notice is in `data/timermicroadjust.LICENSE.txt` |
| Not copied: ERNW's CmControlVector dump | `CmControlVector/CmControlVectorData.json` and the extractor `extractBootValues.py` in `github.com/ernw/insinuator-snippets` (S98, S28), described in ERNW's article (S27). Windows 11 LTSC 24H2, 563 entries. Not extracted for the benchmark build 26300.9457, where only `KiSerializeTimerExpiration` and `KiGlobalTimerResolutionRequests` were read, from a live kernel dump (S87) | No licence in the source repository, so it is linked, not copied. Reproduce on your own build: WinObjEx64 (S29) → Extras → CmControlVector |

## Reading list, annotated

A narrative annotated bibliography, what each source actually establishes, in what order to read them, and what the comment threads add, is kept alongside the research notes rather than here.

## T3, third-party kernel notes

| Source | What was taken | Caveat |
|---|---|---|
| `nohuto`, https://noverse.dev/docs/ | Pseudocode of `KeInitializeTimerTable`, `KiSelectActiveTimerTable`, `KePrepareClockTimerForIdle`, `KeResumeClockTimerFromIdle`; a WinDbg dump of `KPRCB.ClockTimerState`; the `EnablePerCpuClockTickScheduling` value | **T3.** Single pseudonymous author, Hex-Rays pseudocode, mostly 23H2, and the author states behaviour changed in 25H2. Used here as a pointer to a debugger command, never as authority. Claims taken from it are checked on our own builds (disassembly of 19045.6466 and 26100.8737, live kernel dump of 26300.9457) before we state them; a claim not yet checked is attributed to it, not stated as ours |
| `nohuto/regkit` | Boot registry-read traces | **T3.** Our own positive control showed the trace set misses early kernel-init reads. See `R3b` |
