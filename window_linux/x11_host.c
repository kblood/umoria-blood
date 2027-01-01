/* Single-window X11 host. Presents through GLX, or through XPutImage when GLX is unavailable
 * or UMORIA_WIN_NO_GL is set. Not thread-safe: call everything from one thread. */
#define _GNU_SOURCE
#include <GL/gl.h>
#include <GL/glx.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/keysym.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#ifndef GL_CLAMP_TO_EDGE
#define GL_CLAMP_TO_EDGE 0x812F
#endif

enum { EV_NONE = 0, EV_KEY = 1, EV_MOUSE = 2, EV_RESIZE = 3, EV_CLOSE = 4, EV_MOTION = 5 };

static struct {
    Display *dpy;
    int screen;
    Window win;
    Colormap cmap;
    Atom wm_delete;
    Visual *visual;
    int depth;
    int win_w, win_h;
    /* GLX path; glx == NULL selects the XImage path. */
    GLXContext glx;
    GLuint tex;
    int max_tex;
    /* XImage path: the last frame, kept so Expose and resize can redraw it. */
    GC gc;
    unsigned char *frame;
    size_t frame_cap;
    int frame_w, frame_h; /* 0 until the first present (both paths) */
} g;

static int x_error_seen;

static int on_x_error(Display *dpy, XErrorEvent *ev) {
    (void)dpy;
    (void)ev;
    x_error_seen = 1;
    return 0;
}

void umoria_win_close(void) {
    if (!g.dpy) return;
    if (g.glx) {
        if (g.tex) glDeleteTextures(1, &g.tex);
        glXMakeCurrent(g.dpy, None, NULL);
        glXDestroyContext(g.dpy, g.glx);
    }
    if (g.gc) XFreeGC(g.dpy, g.gc);
    if (g.win) XDestroyWindow(g.dpy, g.win);
    if (g.cmap) XFreeColormap(g.dpy, g.cmap);
    XCloseDisplay(g.dpy);
    free(g.frame);
    memset(&g, 0, sizeof g);
}

/* Creates the window on `visual`. Returns 0 and leaves nothing behind on an X error. */
static int make_window(Visual *visual, int depth, int w, int h) {
    Window root = RootWindow(g.dpy, g.screen);
    XSetWindowAttributes a;
    memset(&a, 0, sizeof a);
    x_error_seen = 0;
    g.cmap = XCreateColormap(g.dpy, root, visual, AllocNone);
    a.colormap = g.cmap;
    a.background_pixel = 0;
    a.border_pixel = 0;
    a.event_mask = KeyPressMask | ButtonPressMask | PointerMotionMask | StructureNotifyMask | ExposureMask;
    g.win = XCreateWindow(g.dpy, root, 0, 0, (unsigned)w, (unsigned)h, 0, depth, InputOutput,
                          visual, CWColormap | CWBackPixel | CWBorderPixel | CWEventMask, &a);
    XSync(g.dpy, False);
    if (x_error_seen) {
        /* Either request may have failed, so these may raise ignored errors too. */
        XDestroyWindow(g.dpy, g.win);
        XFreeColormap(g.dpy, g.cmap);
        XSync(g.dpy, False);
        g.win = None;
        g.cmap = None;
        return 0;
    }
    g.visual = visual;
    g.depth = depth;
    return 1;
}

static void drop_window(void) {
    XDestroyWindow(g.dpy, g.win);
    XFreeColormap(g.dpy, g.cmap);
    XSync(g.dpy, False);
    g.win = None;
    g.cmap = None;
}

static int try_glx(int w, int h) {
    int attrs[] = {GLX_RGBA, GLX_DOUBLEBUFFER, GLX_RED_SIZE, 8, GLX_GREEN_SIZE, 8,
                   GLX_BLUE_SIZE, 8, None};
    int err_base, ev_base;
    XVisualInfo *vi;
    int ok;

    if (getenv("UMORIA_WIN_NO_GL")) return 0;
    if (!glXQueryExtension(g.dpy, &err_base, &ev_base)) return 0;
    vi = glXChooseVisual(g.dpy, g.screen, attrs);
    if (!vi) return 0;
    ok = make_window(vi->visual, vi->depth, w, h);
    if (ok) {
        x_error_seen = 0;
        g.glx = glXCreateContext(g.dpy, vi, NULL, True);
        XSync(g.dpy, False);
        ok = g.glx && !x_error_seen && glXMakeCurrent(g.dpy, g.win, g.glx);
        XSync(g.dpy, False);
        ok = ok && !x_error_seen;
        if (!ok) {
            if (g.glx) {
                glXMakeCurrent(g.dpy, None, NULL);
                glXDestroyContext(g.dpy, g.glx);
                g.glx = NULL;
            }
            drop_window();
        }
    }
    XFree(vi);
    if (!ok) return 0;

    glGetIntegerv(GL_MAX_TEXTURE_SIZE, &g.max_tex);
    glGenTextures(1, &g.tex);
    glBindTexture(GL_TEXTURE_2D, g.tex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glDisable(GL_BLEND);
    glDisable(GL_DEPTH_TEST);
    return 1;
}

static int try_ximage(int w, int h) {
    Visual *v = DefaultVisual(g.dpy, g.screen);
    if (v->class != TrueColor && v->class != DirectColor) return 0;
    if (!make_window(v, DefaultDepth(g.dpy, g.screen), w, h)) return 0;
    g.gc = XCreateGC(g.dpy, g.win, 0, NULL);
    return g.gc != NULL;
}

int umoria_win_open(const char *title, int w, int h) {
    int (*old_handler)(Display *, XErrorEvent *);
    int ok;

    if (g.dpy || w <= 0 || h <= 0 || w > 16384 || h > 16384) return 0;
    g.dpy = XOpenDisplay(NULL);
    if (!g.dpy) return 0;
    g.screen = DefaultScreen(g.dpy);
    g.win_w = w;
    g.win_h = h;

    /* The default handler exits the process; a refused GLX context must fall back instead. */
    old_handler = XSetErrorHandler(on_x_error);
    ok = try_glx(w, h) || try_ximage(w, h);
    XSync(g.dpy, False);
    XSetErrorHandler(old_handler);
    if (!ok) {
        umoria_win_close();
        return 0;
    }

    XStoreName(g.dpy, g.win, title ? title : "");
    g.wm_delete = XInternAtom(g.dpy, "WM_DELETE_WINDOW", False);
    XSetWMProtocols(g.dpy, g.win, &g.wm_delete, 1);
    XMapWindow(g.dpy, g.win);
    XFlush(g.dpy);
    return 1;
}

static void redraw_glx(void) {
    glViewport(0, 0, g.win_w, g.win_h);
    glClearColor(0, 0, 0, 1);
    glClear(GL_COLOR_BUFFER_BIT);
    glMatrixMode(GL_PROJECTION);
    glLoadIdentity();
    glMatrixMode(GL_MODELVIEW);
    glLoadIdentity();
    glEnable(GL_TEXTURE_2D);
    glBindTexture(GL_TEXTURE_2D, g.tex);
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
    glBegin(GL_QUADS);
    glTexCoord2f(0, 1); glVertex2f(-1, -1);
    glTexCoord2f(1, 1); glVertex2f(1, -1);
    glTexCoord2f(1, 0); glVertex2f(1, 1);
    glTexCoord2f(0, 0); glVertex2f(-1, 1);
    glEnd();
    glXSwapBuffers(g.dpy, g.win);
}

/* Places an 8-bit channel into the bits of a TrueColor visual mask. */
static unsigned long to_mask(unsigned char c, unsigned long mask) {
    int shift = 0;
    if (!mask) return 0;
    while (!((mask >> shift) & 1)) shift++;
    return ((c * (mask >> shift) + 127) / 255) << shift;
}

static void redraw_ximage(void) {
    unsigned long lut_r[256], lut_g[256], lut_b[256];
    XImage *img = XCreateImage(g.dpy, g.visual, (unsigned)g.depth, ZPixmap, 0, NULL,
                               (unsigned)g.win_w, (unsigned)g.win_h, 32, 0);
    const uint32_t one = 1;
    int host_order = *(const unsigned char *)&one ? LSBFirst : MSBFirst;
    int x, y, i, direct;

    if (!img) return;
    img->data = malloc((size_t)img->bytes_per_line * (size_t)g.win_h);
    if (!img->data) {
        XDestroyImage(img);
        return;
    }
    for (i = 0; i < 256; i++) {
        lut_r[i] = to_mask((unsigned char)i, g.visual->red_mask);
        lut_g[i] = to_mask((unsigned char)i, g.visual->green_mask);
        lut_b[i] = to_mask((unsigned char)i, g.visual->blue_mask);
    }
    direct = img->bits_per_pixel == 32 && img->byte_order == host_order;
    for (y = 0; y < g.win_h; y++) {
        const unsigned char *row =
            g.frame + (size_t)((int64_t)y * g.frame_h / g.win_h) * (size_t)g.frame_w * 4;
        uint32_t *dst = (uint32_t *)(void *)(img->data + (size_t)y * (size_t)img->bytes_per_line);
        for (x = 0; x < g.win_w; x++) {
            const unsigned char *p = row + (size_t)((int64_t)x * g.frame_w / g.win_w) * 4;
            unsigned long px = lut_r[p[0]] | lut_g[p[1]] | lut_b[p[2]];
            if (direct) dst[x] = (uint32_t)px;
            else XPutPixel(img, x, y, px);
        }
    }
    XPutImage(g.dpy, g.win, g.gc, img, 0, 0, 0, 0, (unsigned)g.win_w, (unsigned)g.win_h);
    XDestroyImage(img); /* frees img->data */
    XFlush(g.dpy);
}

static void redraw(void) {
    if (!g.frame_w) return;
    if (g.glx) redraw_glx();
    else redraw_ximage();
}

void umoria_win_present_rgba(const unsigned char *rgba, int w, int h) {
    if (!g.dpy || !rgba || w <= 0 || h <= 0) return;
    if (g.glx) {
        if (w > g.max_tex || h > g.max_tex) return;
        glBindTexture(GL_TEXTURE_2D, g.tex);
        if (w == g.frame_w && h == g.frame_h)
            glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
        else
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
    } else {
        size_t need = (size_t)w * (size_t)h * 4;
        if (need > g.frame_cap) {
            unsigned char *grown = realloc(g.frame, need);
            if (!grown) return;
            g.frame = grown;
            g.frame_cap = need;
        }
        memcpy(g.frame, rgba, need);
    }
    g.frame_w = w;
    g.frame_h = h;
    redraw();
}

/* Returns the reported key code, or 0 for keys the game has no use for. */
static int key_code(XKeyEvent *ev) {
    XKeyEvent plain = *ev;
    KeySym sym = NoSymbol;
    char buf[8];
    int n;

    /* Without ControlMask, Ctrl+P arrives as 'p' plus the ctrl bit instead of byte 0x10. */
    plain.state &= ~(unsigned)ControlMask;
    n = XLookupString(&plain, buf, sizeof buf, &sym, NULL);
    switch (sym) {
    case XK_Return: case XK_KP_Enter: return 1001;
    case XK_Escape: return 1002;
    case XK_BackSpace: return 1003;
    case XK_Tab: case XK_ISO_Left_Tab: return 1004;
    case XK_Up: case XK_KP_Up: return 1005;
    case XK_Down: case XK_KP_Down: return 1006;
    case XK_Left: case XK_KP_Left: return 1007;
    case XK_Right: case XK_KP_Right: return 1008;
    case XK_F1: return 1009;
    case XK_F2: return 1010;
    case XK_F3: return 1011;
    case XK_F4: return 1012;
    case XK_F5: return 1013;
    case XK_F6: return 1014;
    case XK_F7: return 1015;
    case XK_F8: return 1016;
    /* Keypad diagonals with Num Lock off. */
    case XK_KP_Home: return '7';
    case XK_KP_Prior: return '9';
    case XK_KP_End: return '1';
    case XK_KP_Next: return '3';
    case XK_KP_Begin: return '5';
    /* Dead keys on Nordic and other European layouts. */
    case XK_dead_tilde: return '~';
    case XK_dead_circumflex: return '^';
    case XK_dead_grave: return '`';
    default: break;
    }
    return n == 1 && (unsigned char)buf[0] < 128 ? (unsigned char)buf[0] : 0;
}

int umoria_win_poll_event(int *out_type, int *out_a, int *out_b, int *out_mods) {
    *out_type = EV_NONE;
    *out_a = *out_b = *out_mods = 0;
    if (!g.dpy) return 0;

    while (XPending(g.dpy)) {
        XEvent ev;
        XNextEvent(g.dpy, &ev);
        switch (ev.type) {
        case KeyPress: {
            int code = key_code(&ev.xkey);
            if (!code) break;
            *out_type = EV_KEY;
            *out_a = code;
            *out_mods = (ev.xkey.state & ShiftMask ? 1 : 0) | (ev.xkey.state & ControlMask ? 2 : 0);
            return 1;
        }
        case ButtonPress:
            *out_type = EV_MOUSE;
            *out_a = ev.xbutton.x;
            *out_b = ev.xbutton.y;
            *out_mods = (int)ev.xbutton.button;
            return 1;
        case MotionNotify:
            *out_type = EV_MOTION;
            *out_a = ev.xmotion.x;
            *out_b = ev.xmotion.y;
            return 1;
        case ConfigureNotify:
            /* A drag queues many of these; only the newest size matters. */
            while (XCheckTypedWindowEvent(g.dpy, g.win, ConfigureNotify, &ev)) {}
            if (ev.xconfigure.width == g.win_w && ev.xconfigure.height == g.win_h) break;
            g.win_w = ev.xconfigure.width;
            g.win_h = ev.xconfigure.height;
            redraw();
            *out_type = EV_RESIZE;
            *out_a = g.win_w;
            *out_b = g.win_h;
            return 1;
        case Expose:
            if (ev.xexpose.count == 0) redraw();
            break;
        case MappingNotify:
            XRefreshKeyboardMapping(&ev.xmapping);
            break;
        case ClientMessage:
            if ((Atom)ev.xclient.data.l[0] != g.wm_delete) break;
            *out_type = EV_CLOSE;
            return 1;
        default: break;
        }
    }
    return 0;
}

void umoria_win_sleep_ms(int ms) {
    if (ms > 0) usleep((useconds_t)ms * 1000u);
}
