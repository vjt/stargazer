// Copyright (c) 2026 Marcello Barnaba
// All rights reserved.

// You may use this software under the terms of 'INDIGO Astronomy
// open-source license' (see LICENSE.md).

// THIS SOFTWARE IS PROVIDED BY THE AUTHORS 'AS IS' AND ANY EXPRESS
// OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
// WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
// ARE DISCLAIMED. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR ANY
// DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
// DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE
// GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
// INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY,
// WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
// NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
// SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

// This file generated from indigo_ccd_qhy5l.driver

#pragma mark - Includes

#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <assert.h>

//+ include

#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>

#include "indigo_ccd_qhy5l_sensor.h"

//- include

#include <indigo/indigo_driver_xml.h>
#include <indigo/indigo_ccd_driver.h>
#include <indigo/indigo_uni_io.h>
#include <indigo/indigo_usb_utils.h>

#include "indigo_ccd_qhy5l.h"

#pragma mark - Common definitions

#define DRIVER_VERSION       0x03000001
#define DRIVER_NAME          "indigo_ccd_qhy5l"
#define DRIVER_LABEL         "QHY5L-II-M and PoleMaster Camera"
#define CCD_DEVICE_NAME      "%s"
#define MAX_DEVICES          5
#define PRIVATE_DATA         ((qhy5l_private_data *)device->private_data)

//+ define

#define QHY_VENDOR_ID        0x1618
#define QHY5L_PRODUCT_ID     0x0921
#define POLEMASTER_PRODUCT_ID 0x0941
#define USB_TIMEOUT          1000
#define PICTURE_ENDPOINT     0x82
#define IMAGE_WIDTH          1280
#define IMAGE_HEIGHT         960
#define IMAGE_SIZE           (IMAGE_WIDTH * IMAGE_HEIGHT)
// after each picture: aa 11 cc ee and one byte
#define TAIL_SIZE            5
#define TRANSFER_SIZE        16384
#define TRANSFERS            64
// line_length_pck / 12 MHz, and frame_length_lines of them
#define LINE_TIME            (0x1036 / 12e6)
#define FRAME_TIME           (0x03de * LINE_TIME)
#define STANDBY              0x10d8
#define STREAM               0x10dc

//- define

#pragma mark - Private data definition

typedef struct {
	libusb_device *usbdev;
	//+ data
	libusb_device_handle *handle;
	struct libusb_transfer *transfers[TRANSFERS];
	unsigned char *buffer;
	size_t received;
	_Atomic double taken;
	bool ready;
	bool reading;
	pthread_t reader;
	atomic_int queued;
	int all_ended;
	atomic_bool closing;
	atomic_bool wanted;
	bool complete;
	//- data
} qhy5l_private_data;

#pragma mark - Low level code

static indigo_queue *driver_queue = NULL;
static pthread_mutex_t driver_queue_mutex = PTHREAD_MUTEX_INITIALIZER;

//+ code

static bool qhy5l_match(libusb_device *dev, const char **name) {
	static char device_name[INDIGO_NAME_SIZE];
	struct libusb_device_descriptor descriptor;
	if (libusb_get_device_descriptor(dev, &descriptor) < 0 || descriptor.idVendor != QHY_VENDOR_ID) {
		return false;
	}
	if (descriptor.idProduct == QHY5L_PRODUCT_ID) {
		strcpy(device_name, "QHY5L-II-M");
	} else if (descriptor.idProduct == POLEMASTER_PRODUCT_ID) {
		strcpy(device_name, "QHY PoleMaster");
	} else {
		return false;
	}
	char usb_path[INDIGO_NAME_SIZE];
	indigo_get_usb_path(dev, usb_path);
	indigo_make_name_unique(device_name, "%s", usb_path);
	*name = device_name;
	return true;
}

static bool qhy5l_request(indigo_device *device, uint8_t request, uint16_t index, const uint8_t *data, int length) {
	int rc = libusb_control_transfer(PRIVATE_DATA->handle, 0x40, request, 0, index, (unsigned char *)data, length, USB_TIMEOUT);
	if (rc != length) {
		INDIGO_DRIVER_ERROR(DRIVER_NAME, "request %02x, index %04x -> %s", request, index, rc < 0 ? libusb_error_name(rc) : "short transfer");
	}
	return rc == length;
}

static bool qhy5l_write(indigo_device *device, uint16_t address, uint16_t value) {
	uint8_t data[2] = { (uint8_t)(value >> 8), (uint8_t)value };
	return qhy5l_request(device, 0xbb, address, data, sizeof(data));
}

// What the sensor says of itself: bit 0 is on until it takes what was written to it, bit 1 while it is stopped.
static bool qhy5l_wait_status(indigo_device *device, int bit, int value) {
	for (double end = indigo_monotonic_time() + 2 * FRAME_TIME; indigo_monotonic_time() < end; indigo_usleep(5000)) {
		uint8_t status[2] = { 0 };
		if (libusb_control_transfer(PRIVATE_DATA->handle, 0xc0, 0xb7, 0, 0x303c, status, sizeof(status), USB_TIMEOUT) != sizeof(status)) {
			return false;
		}
		if ((status[1] >> bit & 1) == value) {
			return true;
		}
	}
	INDIGO_DRIVER_ERROR(DRIVER_NAME, "Bit %d of the status of the sensor does not become %d", bit, value);
	return false;
}

// "Begin": the camera throws away what it holds and gives the pictures from the next frame on. This and the number of bits
// need the clock of the sensor: they do nothing while it is stopped.
static bool qhy5l_begin(indigo_device *device) {
	static const uint8_t begin = 100;
	return qhy5l_request(device, 0xb3, 0, &begin, 1);
}

static bool qhy5l_setup(indigo_device *device) {
	static const uint8_t zero[4] = { 0 };
	indigo_set_handler_max_run_time(3);
	PRIVATE_DATA->ready = false;
	bool ok = qhy5l_request(device, 0xc8, 0, zero, 1) && qhy5l_request(device, 0xc1, 0, zero, 4);
	ok = ok && qhy5l_write(device, 0x30d4, 0xe00f) && qhy5l_write(device, 0x301a, 0x0001) && qhy5l_write(device, 0x301a, STANDBY);
	indigo_usleep(100000);
	ok = ok && qhy5l_write(device, 0x3088, 0x8000);
	for (unsigned i = 0; ok && i < sizeof(sequencer) / sizeof(sequencer[0]); i++) {
		ok = qhy5l_write(device, 0x3086, sequencer[i]);
	}
	for (unsigned i = 0; ok && i < sizeof(registers) / sizeof(registers[0]); i++) {
		ok = qhy5l_write(device, registers[i].address, registers[i].value);
	}
	// 8 bits: with 16 a line is longer than what the camera can hold, and a piece of one picture in ten is lost while the Canon
	// sends its own
	ok = ok && qhy5l_write(device, 0x3012, 1) && qhy5l_write(device, 0x301a, STREAM) && qhy5l_request(device, 0xcd, 0, zero, 1) && qhy5l_begin(device);
	ok = ok && qhy5l_write(device, 0x301a, STANDBY) && qhy5l_wait_status(device, 1, 1);
	PRIVATE_DATA->ready = ok;
	return ok;
}

static void ccd_exposure_finalizer(indigo_device *device);

static void qhy5l_ended(indigo_device *device) {
	if (--PRIVATE_DATA->queued == 0) {
		PRIVATE_DATA->all_ended = 1;
	}
}

// Each frame ends with a transfer that is not full.
static void LIBUSB_CALL qhy5l_received(struct libusb_transfer *transfer) {
	indigo_device *device = (indigo_device *)transfer->user_data;
	if (transfer->status != LIBUSB_TRANSFER_COMPLETED || PRIVATE_DATA->closing) {
		qhy5l_ended(device);
		return;
	}
	size_t length = transfer->actual_length;
	if (PRIVATE_DATA->wanted && PRIVATE_DATA->received + length <= IMAGE_SIZE + TRANSFER_SIZE) {
		memcpy(PRIVATE_DATA->buffer + FITS_HEADER_SIZE + PRIVATE_DATA->received, transfer->buffer, length);
	}
	PRIVATE_DATA->received += length;
	if (length < TRANSFER_SIZE) {
		double age = indigo_monotonic_time() - PRIVATE_DATA->taken;
		INDIGO_DRIVER_DEBUG(DRIVER_NAME, "%zu bytes after %.2f s", PRIVATE_DATA->received, age);
		// The picture comes one frame time after its exposure, the last short frame well before.
		if (PRIVATE_DATA->wanted && PRIVATE_DATA->taken > 0 && age > fmax(CCD_EXPOSURE_ITEM->number.target, FRAME_TIME) + FRAME_TIME / 2) {
			PRIVATE_DATA->complete = PRIVATE_DATA->received == IMAGE_SIZE + TAIL_SIZE && !memcmp(PRIVATE_DATA->buffer + FITS_HEADER_SIZE + IMAGE_SIZE, "\xaa\x11\xcc\xee", 4);
			PRIVATE_DATA->wanted = false;
			indigo_execute_handler(device, ccd_exposure_finalizer);
		}
		PRIVATE_DATA->received = 0;
	}
	if (libusb_submit_transfer(transfer) < 0) {
		qhy5l_ended(device);
	}
}

// INDIGO has no thread of its own for these transfers. Any thread that waits for an answer over USB may collect the last one:
// so libusb looks at all_ended once it has its lock, and does not wait for an event that never comes. It is given no
// struct timeval: on armhf a time_t has 32 bits here, and 64 in the libusb of Debian 13 (docs/findings.md).
static void *qhy5l_reader(void *data) {
	indigo_device *device = (indigo_device *)data;
	while (!PRIVATE_DATA->all_ended) {
		libusb_handle_events_completed(NULL, &PRIVATE_DATA->all_ended);
	}
	return NULL;
}

// The transfers stay queued from here to the end, also while the sensor is stopped: on the EAGLE CORE, when some are cancelled
// another device on the same hub can lose 1024 bytes, and the Canon a whole picture.
static bool qhy5l_start_reading(indigo_device *device) {
	int rc = 0;
	PRIVATE_DATA->all_ended = 0;
	PRIVATE_DATA->queued = 1; // not a transfer: while they are submitted, those that have ended are not yet all
	for (int i = 0; rc >= 0 && i < TRANSFERS; i++) {
		PRIVATE_DATA->queued++;
		rc = libusb_submit_transfer(PRIVATE_DATA->transfers[i]);
		if (rc < 0) {
			qhy5l_ended(device);
			INDIGO_DRIVER_ERROR(DRIVER_NAME, "libusb_submit_transfer -> %s", libusb_error_name(rc));
		}
	}
	qhy5l_ended(device);
	PRIVATE_DATA->reading = pthread_create(&PRIVATE_DATA->reader, NULL, qhy5l_reader, device) == 0;
	return rc >= 0 && PRIVATE_DATA->reading;
}

static void qhy5l_close(indigo_device *device) {
	if (PRIVATE_DATA->handle != NULL) {
		PRIVATE_DATA->closing = true;
		for (int i = 0; i < TRANSFERS && PRIVATE_DATA->reading; i++) {
			libusb_cancel_transfer(PRIVATE_DATA->transfers[i]);
		}
		if (PRIVATE_DATA->reading) {
			pthread_join(PRIVATE_DATA->reader, NULL);
			PRIVATE_DATA->reading = false;
		}
		libusb_release_interface(PRIVATE_DATA->handle, 0);
		libusb_close(PRIVATE_DATA->handle);
		PRIVATE_DATA->handle = NULL;
	}
	for (int i = 0; i < TRANSFERS; i++) {
		if (PRIVATE_DATA->transfers[i] != NULL) {
			free(PRIVATE_DATA->transfers[i]->buffer);
			libusb_free_transfer(PRIVATE_DATA->transfers[i]);
			PRIVATE_DATA->transfers[i] = NULL;
		}
	}
	free(PRIVATE_DATA->buffer);
	PRIVATE_DATA->buffer = NULL;
}

static bool qhy5l_open(indigo_device *device) {
	int rc = libusb_open(PRIVATE_DATA->usbdev, &PRIVATE_DATA->handle);
	if (rc >= 0) {
		rc = libusb_claim_interface(PRIVATE_DATA->handle, 0);
	}
	if (rc < 0) {
		INDIGO_DRIVER_ERROR(DRIVER_NAME, "The camera cannot be opened: %s", libusb_error_name(rc));
		qhy5l_close(device);
		return false;
	}
	PRIVATE_DATA->buffer = (unsigned char *)indigo_alloc_blob_buffer(FITS_HEADER_SIZE + IMAGE_SIZE + TRANSFER_SIZE);
	for (int i = 0; i < TRANSFERS; i++) {
		PRIVATE_DATA->transfers[i] = libusb_alloc_transfer(0);
		libusb_fill_bulk_transfer(PRIVATE_DATA->transfers[i], PRIVATE_DATA->handle, PICTURE_ENDPOINT, (unsigned char *)indigo_safe_malloc(TRANSFER_SIZE), TRANSFER_SIZE, qhy5l_received, device, 0);
	}
	PRIVATE_DATA->closing = PRIVATE_DATA->wanted = false;
	PRIVATE_DATA->received = 0;
	if (!qhy5l_start_reading(device) || !qhy5l_setup(device)) {
		qhy5l_close(device);
		return false;
	}
	return true;
}

// How many times the light is multiplied: 1, 2, 4 or 8 before it is measured, the rest after, in 32nds.
static bool qhy5l_write_gain(indigo_device *device, double gain) {
	int analog = gain >= 8 ? 3 : gain >= 4 ? 2 : gain >= 2 ? 1 : 0;
	return qhy5l_write(device, 0x30b0, 0x5300 | analog << 4) && qhy5l_write(device, 0x305e, (uint16_t)lround(gain / (1 << analog) * 32));
}

// The first frame after a start is thrown away by the camera. So it is made as short as the sensor can, and the exposure that
// was asked for begins while it is read: the picture is ready one frame time after its exposure. The sensor takes the time of
// the exposure only where a frame begins, and there are 8 ms to write it before the first one: later, there is one more short
// frame. That one looks like a good picture and is dark: only the sensor can say when it took the time.
static bool qhy5l_start_exposure(indigo_device *device) {
	if (!PRIVATE_DATA->ready && !qhy5l_setup(device)) {
		return false;
	}
	uint16_t lines = (uint16_t)fmax(1, lround(CCD_EXPOSURE_ITEM->number.target / LINE_TIME));
	PRIVATE_DATA->taken = 0;
	PRIVATE_DATA->complete = false;
	PRIVATE_DATA->wanted = true;
	double started = indigo_monotonic_time();
	bool ok = qhy5l_write_gain(device, CCD_GAIN_ITEM->number.target) && qhy5l_write(device, 0x3012, 1);
	ok = ok && qhy5l_write(device, 0x301a, STREAM) && qhy5l_begin(device) && qhy5l_write(device, 0x3012, lines) && qhy5l_wait_status(device, 0, 0);
	PRIVATE_DATA->taken = indigo_monotonic_time();
	INDIGO_DRIVER_DEBUG(DRIVER_NAME, "exposure of %d lines taken after %.3f s", lines, PRIVATE_DATA->taken - started);
	PRIVATE_DATA->ready = PRIVATE_DATA->wanted = ok;
	return ok;
}

//- code

//+ ccd.code

// The frame that is wanted has begun: the sensor stops at its end, and does not begin another one.
static void ccd_last_frame_handler(indigo_device *device) {
	if (!qhy5l_write(device, 0x301a, STANDBY)) {
		PRIVATE_DATA->ready = false;
	}
}

static void ccd_exposure_finalizer(indigo_device *device) {
	if (CCD_EXPOSURE_PROPERTY->state != INDIGO_BUSY_STATE) {
		return;
	}
	indigo_cancel_pending_handler(device, ccd_last_frame_handler);
	indigo_cancel_pending_handler(device, ccd_exposure_finalizer);
	PRIVATE_DATA->wanted = false;
	PRIVATE_DATA->ready = PRIVATE_DATA->ready && qhy5l_wait_status(device, 1, 1);
	CCD_EXPOSURE_ITEM->number.value = 0;
	if (PRIVATE_DATA->complete) {
		indigo_process_image(device, PRIVATE_DATA->buffer, IMAGE_WIDTH, IMAGE_HEIGHT, 8, true, true, NULL, false);
		INDIGO_UPDATE_PROPERTY_STATE(CCD_EXPOSURE_PROPERTY, INDIGO_OK_STATE, NULL);
	} else {
		indigo_ccd_failure_cleanup(device);
		INDIGO_UPDATE_PROPERTY_STATE(CCD_EXPOSURE_PROPERTY, INDIGO_ALERT_STATE, "The camera gave no whole picture");
	}
}

//- ccd.code

#pragma mark - High level code (ccd)

static void ccd_connection_handler(indigo_device *device) {
	if (CONNECTION_CONNECTED_ITEM->sw.value) {
		bool connection_result = true;
		connection_result = qhy5l_open(device);
		if (connection_result) {
			CONNECTION_PROPERTY->state = INDIGO_OK_STATE;
			indigo_send_message(device, OK_PROPERTY, "Connected to %s", device->name);
		} else {
			indigo_send_message(device, ALERT_PROPERTY, "Failed to connect to %s", device->name);
			CONNECTION_PROPERTY->state = INDIGO_ALERT_STATE;
			indigo_set_switch(CONNECTION_PROPERTY, CONNECTION_DISCONNECTED_ITEM, true);
		}
	} else {
		indigo_cancel_pending_handlers(device);
		// Cancelled change handlers must not leave properties BUSY: a new session starts in a clean state.
		indigo_property *cancelled_properties[] = {
			CCD_EXPOSURE_PROPERTY,
			CCD_ABORT_EXPOSURE_PROPERTY,
			CCD_GAIN_PROPERTY,
		};
		for (unsigned i = 0; i < sizeof(cancelled_properties) / sizeof(cancelled_properties[0]); i++) {
			if (cancelled_properties[i] != NULL && cancelled_properties[i]->state == INDIGO_BUSY_STATE) {
				cancelled_properties[i]->state = INDIGO_OK_STATE;
			}
		}
		qhy5l_close(device);
		indigo_send_message(device, OK_PROPERTY, "Disconnected from %s", device->name);
		CONNECTION_PROPERTY->state = INDIGO_OK_STATE;
	}
	indigo_ccd_change_property(device, NULL, CONNECTION_PROPERTY);
}

static void ccd_exposure_handler(indigo_device *device) {
	//+ ccd.CCD_EXPOSURE.on_change
	indigo_use_shortest_exposure_if_bias(device);
	if (qhy5l_start_exposure(device)) {
		indigo_ccd_exposure_setup(device);
		indigo_execute_handler_in(device, 1.3 * FRAME_TIME, ccd_last_frame_handler);
		indigo_execute_handler_in(device, CCD_EXPOSURE_ITEM->number.target + 4 * FRAME_TIME, ccd_exposure_finalizer);
	} else {
		indigo_ccd_failure_cleanup(device);
		INDIGO_UPDATE_PROPERTY_STATE(CCD_EXPOSURE_PROPERTY, INDIGO_ALERT_STATE, "The exposure does not start");
	}
	//- ccd.CCD_EXPOSURE.on_change
}

static void ccd_abort_exposure_handler(indigo_device *device) {
	//+ ccd.CCD_ABORT_EXPOSURE.on_change
	if (CCD_EXPOSURE_PROPERTY->state == INDIGO_BUSY_STATE) {
		indigo_cancel_pending_handler(device, ccd_last_frame_handler);
		indigo_cancel_pending_handler(device, ccd_exposure_finalizer);
		PRIVATE_DATA->wanted = false;
		// nothing cuts an exposure short but a reset of the sensor
		PRIVATE_DATA->ready = false;
	}
	indigo_ccd_abort_exposure_cleanup(device);
	INDIGO_UPDATE_PROPERTY_STATE(CCD_ABORT_EXPOSURE_PROPERTY, INDIGO_OK_STATE, NULL);
	//- ccd.CCD_ABORT_EXPOSURE.on_change
}

#pragma mark - Device API (ccd)

static indigo_result ccd_enumerate_properties(indigo_device *device, indigo_client *client, indigo_property *property);

static indigo_result ccd_attach(indigo_device *device) {
	if (indigo_ccd_attach(device, DRIVER_NAME, DRIVER_VERSION) == INDIGO_OK) {
		//+ ccd.on_attach
		CCD_INFO_WIDTH_ITEM->number.value = CCD_FRAME_WIDTH_ITEM->number.value = CCD_FRAME_WIDTH_ITEM->number.max = CCD_FRAME_LEFT_ITEM->number.max = IMAGE_WIDTH;
		CCD_INFO_HEIGHT_ITEM->number.value = CCD_FRAME_HEIGHT_ITEM->number.value = CCD_FRAME_HEIGHT_ITEM->number.max = CCD_FRAME_TOP_ITEM->number.max = IMAGE_HEIGHT;
		CCD_INFO_PIXEL_SIZE_ITEM->number.value = CCD_INFO_PIXEL_WIDTH_ITEM->number.value = CCD_INFO_PIXEL_HEIGHT_ITEM->number.value = 3.75;
		CCD_INFO_MAX_HORIZONAL_BIN_ITEM->number.value = CCD_INFO_MAX_VERTICAL_BIN_ITEM->number.value = 1;
		CCD_INFO_BITS_PER_PIXEL_ITEM->number.value = CCD_FRAME_BITS_PER_PIXEL_ITEM->number.value = CCD_FRAME_BITS_PER_PIXEL_ITEM->number.min = CCD_FRAME_BITS_PER_PIXEL_ITEM->number.max = 8;
		CCD_FRAME_PROPERTY->perm = INDIGO_RO_PERM;
		CCD_BIN_HORIZONTAL_ITEM->number.value = CCD_BIN_HORIZONTAL_ITEM->number.target = CCD_BIN_HORIZONTAL_ITEM->number.min = CCD_BIN_HORIZONTAL_ITEM->number.max = 1;
		CCD_BIN_VERTICAL_ITEM->number.value = CCD_BIN_VERTICAL_ITEM->number.target = CCD_BIN_VERTICAL_ITEM->number.min = CCD_BIN_VERTICAL_ITEM->number.max = 1;
		CCD_EXPOSURE_ITEM->number.min = LINE_TIME;
		CCD_EXPOSURE_ITEM->number.max = floor(0xffff * LINE_TIME);
		CCD_GAIN_ITEM->number.min = 1;
		CCD_GAIN_ITEM->number.max = 60;
		CCD_GAIN_ITEM->number.value = CCD_GAIN_ITEM->number.target = 8;
		//- ccd.on_attach
		CCD_EXPOSURE_PROPERTY->hidden = false;
		CCD_ABORT_EXPOSURE_PROPERTY->hidden = false;
		CCD_GAIN_PROPERTY->hidden = false;
		INDIGO_DEVICE_ATTACH_LOG(DRIVER_NAME, device->name);
		return ccd_enumerate_properties(device, NULL, NULL);
	}
	return INDIGO_FAILED;
}

static indigo_result ccd_enumerate_properties(indigo_device *device, indigo_client *client, indigo_property *property) {
	return indigo_ccd_enumerate_properties(device, client, property);
}

static indigo_result ccd_change_property(indigo_device *device, indigo_client *client, indigo_property *property) {
	if (indigo_property_match_changeable(CONNECTION_PROPERTY, property)) {
		INDIGO_PROCESS_QUEUED_CONNECT(driver_queue, &driver_queue_mutex, ccd_connection_handler);
		return INDIGO_OK;
	} else if (indigo_property_match_changeable(CCD_EXPOSURE_PROPERTY, property)) {
		INDIGO_COPY_VALUES_PROCESS_CHANGE(CCD_EXPOSURE_PROPERTY, ccd_exposure_handler);
		return INDIGO_OK;
	} else if (indigo_property_match_changeable(CCD_ABORT_EXPOSURE_PROPERTY, property)) {
		INDIGO_COPY_VALUES_PROCESS_URGENT_CHANGE(CCD_ABORT_EXPOSURE_PROPERTY, ccd_abort_exposure_handler);
		return INDIGO_OK;
	} else if (indigo_property_match_changeable(CCD_GAIN_PROPERTY, property)) {
		indigo_property_copy_values(CCD_GAIN_PROPERTY, property, false);
		CCD_GAIN_PROPERTY->state = INDIGO_OK_STATE;
		indigo_update_property(device, CCD_GAIN_PROPERTY, NULL);
		return INDIGO_OK;
	}
	return indigo_ccd_change_property(device, client, property);
}

static indigo_result ccd_detach(indigo_device *device) {
	if (IS_CONNECTED) {
		indigo_set_switch(CONNECTION_PROPERTY, CONNECTION_DISCONNECTED_ITEM, true);
		ccd_connection_handler(device);
	}
	INDIGO_DEVICE_DETACH_LOG(DRIVER_NAME, device->name);
	return indigo_ccd_detach(device);
}

#pragma mark - Device templates

static indigo_device ccd_template = INDIGO_DEVICE_INITIALIZER(CCD_DEVICE_NAME, ccd_attach, ccd_enumerate_properties, ccd_change_property, NULL, ccd_detach);

#pragma mark - Hot-plug code

static indigo_device *devices[MAX_DEVICES];

static indigo_result verify_devices_disconnected(void) {
	for (int i = 0; i < MAX_DEVICES; i++) {
		VERIFY_NOT_CONNECTED(devices[i]);
	}
	return INDIGO_OK;
}

static void process_plug_event_handler(indigo_device *device, void *data) {
	indigo_set_handler_max_run_time(1);
	libusb_device *dev = (libusb_device *)data;
	bool dev_ref_transferred = false;
	qhy5l_private_data *private_data = NULL;
	for (int i = 0; i < MAX_DEVICES; i++) {
		if (devices[i] && ((qhy5l_private_data *)devices[i]->private_data)->usbdev == dev) {
			libusb_unref_device(dev);
			return;
		}
	}
	const char *name;
	if (qhy5l_match(dev, &name)) {
		private_data = (qhy5l_private_data *)indigo_safe_malloc(sizeof(qhy5l_private_data));
		private_data->usbdev = dev;
			indigo_device *ccd = (indigo_device *)indigo_safe_malloc_copy(sizeof(indigo_device), &ccd_template);
			ccd->private_data = private_data;
			snprintf(ccd->name, INDIGO_NAME_SIZE, "%s", name);
			bool ccd_attached = false;
			for (int j = 0; j < MAX_DEVICES; j++) {
				if (devices[j] == NULL) {
					devices[j] = ccd;
					if (indigo_attach_device(ccd) == INDIGO_OK) {
						dev_ref_transferred = true;
						ccd_attached = true;
					} else {
						devices[j] = NULL;
					}
					break;
				}
			}
			if (!ccd_attached) {
				indigo_safe_free(ccd);
				indigo_safe_free(private_data);
				libusb_unref_device(dev);
				return;
			}
	}
	if (!dev_ref_transferred) {
		indigo_safe_free(private_data);
		libusb_unref_device(dev);
	}
}

static void process_unplug_event_handler(indigo_device *device, void *data) {
	libusb_device *dev = (libusb_device *)data;
	qhy5l_private_data *private_data = NULL;
	for (int j = MAX_DEVICES - 1; j >= 0; j--) {
		if (devices[j] != NULL) {
			indigo_device *device = devices[j];
			if (PRIVATE_DATA->usbdev == dev) {
				private_data = PRIVATE_DATA;
				indigo_detach_device(device);
				indigo_safe_free(device);
				devices[j] = NULL;
			}
		}
	}
	if (private_data != NULL) {
		libusb_unref_device(dev);
		indigo_safe_free(private_data);
	}
	libusb_unref_device(dev);
}

static int hotplug_callback(libusb_context *ctx, libusb_device *dev, libusb_hotplug_event event, void *user_data) {
	switch (event) {
		case LIBUSB_HOTPLUG_EVENT_DEVICE_ARRIVED: {
			dev = libusb_ref_device(dev);
			indigo_queue_add_with_data(driver_queue, NULL, INDIGO_TASK_PRIORITY_NORMAL, 0, process_plug_event_handler, dev, &driver_queue_mutex);
			break;
		}
		case LIBUSB_HOTPLUG_EVENT_DEVICE_LEFT: {
			dev = libusb_ref_device(dev);
			indigo_queue_add_with_data(driver_queue, NULL, INDIGO_TASK_PRIORITY_NORMAL, 0, process_unplug_event_handler, dev, &driver_queue_mutex);
			break;
		}
		default:
			break;
	}
	return 0;
}

static libusb_hotplug_callback_handle callback_handle;

#pragma mark - Main code

indigo_result indigo_ccd_qhy5l(indigo_driver_action action, indigo_driver_info *info) {
	static indigo_driver_action last_action = INDIGO_DRIVER_SHUTDOWN;

	SET_DRIVER_INFO(info, DRIVER_LABEL, __FUNCTION__, DRIVER_VERSION, false, last_action);

	if (action == last_action) {
		return INDIGO_OK;
	}

	switch (action) {
		case INDIGO_DRIVER_INIT: {
			last_action = action;
			for (int i = 0; i < MAX_DEVICES; i++) {
				devices[i] = NULL;
			}
			driver_queue = indigo_queue_create(NULL);
			if (driver_queue == NULL) {
				INDIGO_DRIVER_ERROR(DRIVER_NAME, "Failed to create driver queue");
				last_action = INDIGO_DRIVER_SHUTDOWN;
				return INDIGO_FAILED;
			}
			indigo_queue_set_name(driver_queue, "Queue " DRIVER_LABEL);
			indigo_start_usb_event_handler();
			int rc = libusb_hotplug_register_callback(NULL, (libusb_hotplug_event)(LIBUSB_HOTPLUG_EVENT_DEVICE_ARRIVED | LIBUSB_HOTPLUG_EVENT_DEVICE_LEFT), LIBUSB_HOTPLUG_ENUMERATE, LIBUSB_HOTPLUG_MATCH_ANY, LIBUSB_HOTPLUG_MATCH_ANY, LIBUSB_HOTPLUG_MATCH_ANY, hotplug_callback, NULL, &callback_handle);
			INDIGO_DRIVER_DEBUG(DRIVER_NAME, "libusb_hotplug_register_callback ->  %s", rc < 0 ? libusb_error_name(rc) : "OK");
			if (rc < 0) {
				indigo_queue_delete(&driver_queue);
				last_action = INDIGO_DRIVER_SHUTDOWN;
				return INDIGO_FAILED;
			}
			break;

		}
		case INDIGO_DRIVER_SHUTDOWN: {
			pthread_mutex_lock(&driver_queue_mutex);
			indigo_result shutdown_result = verify_devices_disconnected();
			pthread_mutex_unlock(&driver_queue_mutex);
			if (shutdown_result != INDIGO_OK) {
				return shutdown_result;
			}
			last_action = action;
			libusb_hotplug_deregister_callback(NULL, callback_handle);
			INDIGO_DRIVER_DEBUG(DRIVER_NAME, "libusb_hotplug_deregister_callback");
			indigo_queue_drain(driver_queue);
			for (int i = 0; i < MAX_DEVICES; i++) {
				if (devices[i] != NULL) {
					indigo_device *device = devices[i];
					process_unplug_event_handler(NULL, libusb_ref_device(PRIVATE_DATA->usbdev));
				}
			}
			indigo_queue_delete(&driver_queue);
			break;

		}
		case INDIGO_DRIVER_INFO:
			break;
	}

	return INDIGO_OK;
}
