/*
 * KS Look Around -- the small plug-in Assetto Corsa EVO loads for head tracking.
 *
 * The game supports TrackIR: it asks a library called NPClient64.dll "which way is the head turned?"
 * for every picture it draws. This library answers with two things added together:
 *
 *   1. the view you turned with the mouse, from the helper (ks_look_around.py), and
 *   2. the pose from OpenTrack, when that runs, so head tracking keeps working.
 *
 * It reads and writes two small blocks of shared memory and nothing else: no files, no network, no
 * hooks, no changes to the game. Without the helper it answers "straight ahead".
 *
 * Build:  zig cc -target x86_64-windows-gnu -shared -O2 -s -o NPClient64.dll NPClient64.c
 *
 * The function list, the signature and the layout of the data follow the NPClient library of OpenTrack
 * (https://github.com/opentrack/opentrack), written by Stanislaw Halik and others.
 */
#include <windows.h>
#include <math.h>
#include <string.h>

#define EXPORT(name) __declspec(dllexport) int __stdcall name
#define FULL 16383.0f      /* this number means 180 degrees */
#define HALF_TURN 180.0f
#define PI 3.14159265f
#define TIMEOUT_MS 3000    /* without news from the helper for that long the view goes back */
#define RETURN_MS 150.0f
#define LAYOUT 1

typedef struct {            /* what the game gets */
    short status, frame;
    unsigned checksum;
    float roll, pitch, yaw; /* + is to the left; pitch + is down */
    float x, y, z;
    float unused[9];
} Answer;

typedef struct { char library[200], application[200]; } Signature;

typedef struct {            /* shared with ks_look_around.py: 64 bytes */
    unsigned layout;
    unsigned beat;          /* GetTickCount of the helper's last sign of life */
    float left, up;         /* degrees */
    float smooth_ms;
    unsigned loaded;        /* set here: the process that loaded this library */
    unsigned asked;         /* set here: how often the game asked */
    unsigned spare[9];
} Board;

typedef struct {            /* OpenTrack's block, the FreeTrack layout */
    int data_id, width, height;
    float yaw, pitch, roll, x, y, z; /* radians and millimeters */
    float other[14];
    int game, table[2], game_answer;
} FreeTrack;                /* data_id counts up with every new pose */

static Board volatile *board;
static FreeTrack volatile *head;
static float left, up;
static LARGE_INTEGER last, per_second;

static void *open_block(const char *name, unsigned size)
{
    HANDLE map = CreateFileMappingA(INVALID_HANDLE_VALUE, 0, PAGE_READWRITE, 0, size, name);
    return map ? MapViewOfFile(map, FILE_MAP_ALL_ACCESS, 0, 0, size) : 0;
}

static void open_blocks(void)
{
    if (!board && (board = open_block("Local\\KS_LookAround", sizeof(Board)))) board->loaded = GetCurrentProcessId();
    if (!head) head = open_block("FT_SharedMem", sizeof(FreeTrack));
}

static float sound_number(float value, float limit)
{
    if (!(value == value)) return 0;
    return value > limit ? limit : value < -limit ? -limit : value;
}

/* Is OpenTrack sending? After it closes, its last pose would stay in the block forever. */
static int head_moves(void)
{
    static int seen;
    static unsigned since;

    if (!head) return 0;
    if (head->data_id != seen) { seen = head->data_id; since = GetTickCount(); }
    return seen && GetTickCount() - since < TIMEOUT_MS;
}

/* Glide towards the wanted view: the same speed at any frame rate. */
static void turn(void)
{
    LARGE_INTEGER now;
    float want_left = 0, want_up = 0, ms = RETURN_MS, passed, share;

    QueryPerformanceCounter(&now);
    if (!per_second.QuadPart) { QueryPerformanceFrequency(&per_second); last = now; }
    passed = (float)((double)(now.QuadPart - last.QuadPart) * 1000.0 / (double)per_second.QuadPart);
    last = now;

    if (board && board->layout == LAYOUT && GetTickCount() - board->beat < TIMEOUT_MS) {
        want_left = sound_number(board->left, HALF_TURN);
        want_up = sound_number(board->up, 90);
        ms = sound_number(board->smooth_ms, 1000);
    }
    share = ms > 0.5f ? 1.0f - expf(-passed / ms) : 1.0f;
    left += (want_left - left) * share;
    up += (want_up - up) * share;
    if (fabsf(want_left - left) < 0.005f) left = want_left;
    if (fabsf(want_up - up) < 0.005f) up = want_up;
}

EXPORT(NP_GetData)(Answer *answer)
{
    static short frame;

    if (!answer) return 1;
    open_blocks();
    turn();
    memset(answer, 0, sizeof *answer);
    answer->frame = ++frame;
    answer->yaw = left * FULL / HALF_TURN;
    answer->pitch = -up * FULL / HALF_TURN;
    if (head_moves()) {
        answer->yaw += head->yaw * FULL / PI;
        answer->pitch += head->pitch * FULL / PI;
        answer->roll = head->roll * FULL / PI;
        answer->x = head->x * FULL / 500;
        answer->y = head->y * FULL / 500;
        answer->z = head->z * FULL / 500;
    }
    answer->yaw = sound_number(answer->yaw, FULL);
    answer->pitch = sound_number(answer->pitch, FULL);
    answer->roll = sound_number(answer->roll, FULL);
    answer->x = sound_number(answer->x, FULL);
    answer->y = sound_number(answer->y, FULL);
    answer->z = sound_number(answer->z, FULL);
    if (board) board->asked++;
    return 0;
}

/* The two texts every TrackIR game compares before it trusts the library. OpenTrack sends the same. */
EXPORT(NP_GetSignature)(Signature *signature)
{
    if (!signature) return 1;
    memset(signature, 0, sizeof *signature);
    strcpy(signature->library,
        "precise head tracking\n put your head into the game\n now go look around\n\n Copyright EyeControl Technologies");
    strcpy(signature->application,
        "hardware camera\n software processing data\n track user movement\n\n Copyright EyeControl Technologies");
    return 0;
}

EXPORT(NP_RegisterProgramProfileID)(unsigned short id)
{
    open_blocks();
    if (head) head->game = id; /* OpenTrack shows the name of the game from this */
    return 0;
}

EXPORT(NP_QueryVersion)(unsigned short *version) { if (version) *version = 0x0500; return 0; }
EXPORT(NP_RegisterWindowHandle)(HWND window) { (void)window; return 0; }
EXPORT(NP_UnregisterWindowHandle)(void) { return 0; }
EXPORT(NP_RequestData)(unsigned short wanted) { (void)wanted; return 0; }
EXPORT(NP_GetParameter)(int a, int b) { (void)a; (void)b; return 0; }
EXPORT(NP_SetParameter)(int a, int b) { (void)a; (void)b; return 0; }
EXPORT(NP_StartCursor)(void) { return 0; }
EXPORT(NP_StopCursor)(void) { return 0; }
EXPORT(NP_ReCenter)(void) { return 0; }
EXPORT(NP_StartDataTransmission)(void) { open_blocks(); return 0; }
EXPORT(NP_StopDataTransmission)(void) { return 0; }
