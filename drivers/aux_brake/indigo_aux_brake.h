#ifndef aux_brake_h
#define aux_brake_h

#include <indigo/indigo_driver.h>

#ifdef __cplusplus
extern "C" {
#endif

INDIGO_EXTERN indigo_result indigo_aux_brake(indigo_driver_action action, indigo_driver_info *info);

#ifdef __cplusplus
}
#endif

#endif
