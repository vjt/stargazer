// What INDIGO's mirror says of the mount, in the words of the page and of the keeper. No browser in here.

const spot = (items, field) => items.RA && items.DEC ? { ra: items.RA[field], dec: items.DEC[field] } : null;

export function mount(m, live = true) {
  const list = Object.entries(m.items('FILTER_MOUNT_LIST')).filter(([name]) => name !== 'NONE');
  const place = m.items('MOUNT_EQUATORIAL_COORDINATES');
  const connected = live && list.some(([, i]) => i.value) && m.state('FILTER_MOUNT_LIST') === 'Ok' && Boolean(place.RA);
  // Some mounts say on which side of the pier they are, and none when nobody has told them where they look.
  const side = m.items('MOUNT_SIDE_OF_PIER'), known = connected && (!side.EAST || side.EAST.value || side.WEST.value);
  // By hand it moves while an axis has a direction. Not while INDIGO calls the axis Busy: sometimes it never says that this has ended (docs/findings.md).
  const moving = connected && (['AGENT_START_PROCESS', 'MOUNT_EQUATORIAL_COORDINATES'].some(name => m.state(name) === 'Busy') || ['MOUNT_MOTION_RA', 'MOUNT_MOTION_DEC'].some(name => Object.values(m.items(name)).some(i => i.value)));
  const parkedOrParking = connected && m.value('MOUNT_PARK', 'PARKED');
  return {
    connected, known, moving, byHand: moving && !parkedOrParking && m.state('AGENT_START_PROCESS') !== 'Busy', mounts: list.map(([name, i]) => ({ name, chosen: i.value })),
    parking: moving && parkedOrParking, parked: !moving && parkedOrParking,
    tracking: connected && m.value('MOUNT_TRACKING', 'ON'),
    at: known ? spot(place, 'value') : null, goal: connected ? spot(place, 'target') : null,
    side: known ? ['EAST', 'WEST'].find(s => side[s]?.value) : undefined,
  };
}

export const east = lon => ((lon + 540) % 360) - 180;

export function site(m, name = 'GEOGRAPHIC_COORDINATES') {
  const lat = m.value(name, 'LATITUDE'), lon = m.value(name, 'LONGITUDE');
  return lat !== undefined && (lat || lon) ? { lat, lon: east(lon), elevation: m.value(name, 'ELEVATION') || 0 } : null;
}
