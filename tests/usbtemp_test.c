// SPDX-License-Identifier: GPL-2.0-only
// Compile the real charger callback and monitor against fake IIO, GPIO and PMIC I/O.
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include "op_charge.h"

#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define BIT(n) (1 << (n))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define IS_ERR_OR_NULL(p) (!(p))
#define pr_err(...)
#define pr_err_ratelimited(...)
#define chg_err(...)
#define printk(...)
#define mutex_lock(p) assert(++*(p) == 1)
#define mutex_unlock(p) assert(--*(p) == 0)
#define wait_event_interruptible(w, c) assert(c)
#define msleep(n) ((void)(n))
#define mdelay(n) ((void)(n))
#define gpio_is_valid(n) false
#define gpio_get_value(n) 0
#define oplus_set_usbtemp_wakelock(v) ((void)0)
#define SMART_CHARGE_USER_OTHER 0
#define SMART_CHARGE_USER_USBTEMP 1
#define USBTEMP_DEFAULT_VOLT_VALUE_MV 950
#define TYPE_C_STATE_MACHINE_STATUS_REG 1
#define TYPEC_ATTACH_DETACH_STATE_BIT 1
#define USBIN_BASE 2
#define INT_RT_STS_OFFSET 0
#define USBIN_PLUGIN_RT_STS_BIT 1
typedef unsigned char u8;

struct iio_channel { int uv, reads, failures; };
struct smb_charger {
    struct {struct iio_channel *usbtemp_v_chan, *usbtemp_sup_v_chan;} iio;
    int adc_lock, pinctrl_mutex, pr_swap_in_progress;
};
struct smb5 {struct smb_charger chg;};
struct oplus_chg_chip;
struct ops {
    void (*get_usbtemp_volt)(struct oplus_chg_chip *);
    int (*get_charger_volt)(void);
    bool (*oplus_usbtemp_monitor_condition)(void);
    int (*recovery_usbtemp)(void *);
};
struct oplus_chg_chip {
    struct ops *chg_ops;
    struct {struct smb5 *smb5_chip;} pmic_spmi;
    struct {int dischg_enable, dischg_disable, pinctrl;} normalchg_gpio;
    int *con_volt, *con_temp, len_array;
    int usbtemp_volt_l, usbtemp_volt_r, usb_temp_l, usb_temp_r;
    int tbatt_temp, usbtemp_batttemp_gap, usbtemp_batttemp_high_gap;
    int smart_charge_user, usbtemp_cool_down, usb_status;
    bool cool_down_done, dischg_flag;
};
static struct iio_channel left, right;
static int remaining, actions, usbtemp_debug, attached, vbus, pin_error, read_error;
static int get_project(void) { return 19721; }
static int kthread_should_stop(void) { return remaining-- <= 0; }
static int voltage(void) { return 5000; }
static bool present(void) { return vbus; }
static int pinctrl_select_state(int pin, int state) { return pin_error; }
static int smblib_read(struct smb_charger *chg, int reg, u8 *value) {
    assert(chg->pinctrl_mutex);
    if (reg == read_error) return -EIO;
    *value = reg == TYPE_C_STATE_MACHINE_STATUS_REG ? attached : vbus;
    return 0;
}
static int iio_read_channel_processed(struct iio_channel *chan, int *uv) {
    chan->reads++;
    if (chan->uv < 0 || chan->reads <= chan->failures) return -EIO;
    *uv = chan->uv;
    return 1;
}
static void oplus_usbtemp_dischg_action(struct oplus_chg_chip *chip) {
    assert(chip->dischg_flag);
    chip->usb_status = 1;
    actions++;
}
#include "reader.inc"
#include "monitor.inc"

static struct smb5 smb = {.chg.iio = {&left, &right}};
static struct ops ops = {oplus_get_usbtemp_volt, voltage, present, recover_usb_ntc_19721};
static struct oplus_chg_chip chip;
static void reset(int l, int r) {
    chip = (struct oplus_chg_chip){.chg_ops=&ops, .pmic_spmi={&smb},
        .normalchg_gpio={1,1,1}, .tbatt_temp=300,
        .usbtemp_batttemp_gap=12, .usbtemp_batttemp_high_gap=12};
    left = (struct iio_channel){.uv=l};
    right = (struct iio_channel){.uv=r};
    attached = vbus = 1;
    actions = 0;
}
static void step(bool tripped) {
    remaining = 1;
    assert(oplus_usbtemp_monitor_common(&chip) == 0);
    if (chip.dischg_flag != tripped || chip.usb_status != tripped)
        fprintf(stderr, "inputs %d/%d uV, temperatures %d/%d C, actions %d, expected trip %d\n",
                left.uv, right.uv, chip.usb_temp_l, chip.usb_temp_r, actions, tripped);
    assert(chip.dischg_flag == tripped && chip.usb_status == tripped);
    assert(!smb.chg.adc_lock && !smb.chg.pinctrl_mutex);
}
int main(void) {
    reset(1192000, 1192000);
    step(false);
    assert(chip.usb_temp_l == 25 && chip.usb_temp_r == 25 && left.reads == 3);
    // A rapid rise below 57 C must still use the existing relative trip.
    left.uv = 800000;
    step(false);
    assert(chip.usb_temp_l == 44); // 449 tenths after integer interpolation
    left.uv = 730000;
    step(true);
    assert(chip.usb_temp_l == 49 && actions == 1);
    // A new connection must not inherit the rise window from before unplug.
    attached = vbus = 0;
    left.uv = 1192000;
    step(false);
    reset(600000, 1192000);
    step(false);
    assert(chip.usb_temp_l == 56);
    reset(590000, 1192000);
    step(true);
    assert(chip.usb_temp_l == 57 && left.reads == 9 && actions == 1);
    reset(1192000, 540000);
    step(true);
    assert(chip.usb_temp_r == 60 && actions == 1);
    reset(-1, 540000);
    step(true);
    assert(!chip.usbtemp_volt_l && chip.usb_temp_r == 60 && left.reads == 3);
    reset(540000, -1);
    step(true);
    assert(!chip.usbtemp_volt_r && chip.usb_temp_l == 60 && right.reads == 3);
    reset(1192000, 1192000);
    left.failures = 2;
    step(false);
    assert(left.reads == 5 && chip.usb_temp_l == 25);
    reset(0, 1800000);
    step(true);
    assert(!chip.usbtemp_volt_l && !chip.usbtemp_volt_r);
    reset(100000, 1192000);
    step(true);
    reset(-1, -1);
    step(true);
    // No release on a failed sensor, residual heat, attachment or I/O error.
    vbus = attached = 0;
    left.uv = 1192000;
    step(true);
    right.uv = 600000;
    step(true);
    right.uv = 1192000;
    attached = 1;
    step(true);
    attached = 0; vbus = 1;
    step(true);
    vbus = 0; read_error = TYPE_C_STATE_MACHINE_STATUS_REG;
    step(true);
    read_error = USBIN_BASE;
    step(true);
    read_error = 0; pin_error = -EIO;
    step(true);
    pin_error = 0; smb.chg.pr_swap_in_progress = 1;
    step(true);
    smb.chg.pr_swap_in_progress = 0;
    step(false);
    assert(actions == 1);
    puts("USB: NTC conversion, absolute and rapid-rise trips, failed inputs, retries and recovery passed");
}
