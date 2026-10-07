"""Conservative one-cycle fallback; boundaries never come from numeric values."""
import struct

from land_statistics import select_statistics, DISCHARGE
from neware_extract import ExtractionError


def last_cycle_boundary(blob, cycle_mode, error_offset):
    """Return one certified final boundary, or None; never repeatedly trim.

    Scan the whole structural stream so a later cycle prevents discarding an
    interior error. References or retention configuration in the discarded
    suffix could affect earlier rows, so those combinations remain strict.
    The retained prefix is independently decoded and assigned by the caller.
    """
    try:
        policy = select_statistics(blob, cycle_mode)
    except ExtractionError:
        return None
    first_flag = int(policy['first_mode'] == DISCHARGE)
    counter = blob[4:8] == b'\x02\x01\x01\x00'
    allowed = {0x33, 0x88, 0x91, 0x92} if counter else {0x33, 0x88, 0x23}
    markers, sensitive = [], []
    offset, previous_time, active_for_marker = 64, None, False
    marker, mode = None, None
    end = len(blob)//16*16
    while offset < end:
        signature, word1, word2, word3 = struct.unpack_from('<4I', blob, offset)
        if signature == 0xffffaaaa:
            trailer = offset+16+(word1 >> 16)
            if (trailer % 16 or trailer+16 > end
                    or blob[trailer:trailer+4] != b'\xbb\xbb\xff\xff'
                    or blob[trailer+4:trailer+16] != blob[offset+4:offset+16]):
                return None
            if word1 & 65535 == 0x13:
                sensitive.append(offset)
            offset = trailer+16
            continue
        if signature in (0xffffcccc, 0xffffcccd):
            kind = word1 & 65535
            if kind == 0x44:
                flag, native = word2, word3 >> 16
                if flag not in (0, 1):
                    return None
                marker = (offset, flag, native)
                active_for_marker = False
            elif kind == 0x22:
                source_mode = word2 & 255
                mode = source_mode if counter else {2: 0x75, 3: 0x76}.get(source_mode, source_mode)
                if mode not in (0x70, 0x75, 0x76): return None
                if previous_time is not None and word3 < previous_time: return None
                previous_time = word3
                if mode != 0x70:
                    if not marker or marker[1] != int(mode == DISCHARGE): return None
                    # Startup rest may have its own unused cycle marker. Only
                    # active groups define cycles, as in the strict assignment.
                    if not markers or marker[0] != markers[-1][0]:
                        _, flag, native = marker
                        if markers:
                            if flag == markers[-1][1]: return None
                            if not counter and native != markers[-1][2]+int(flag == 0): return None
                        elif not counter and native != int(flag == 0):
                            return None
                        if counter and native != 0: return None
                        markers.append(marker)
                    active_for_marker = True
            elif kind in (0xb1, 0xb2):
                sensitive.append(offset)
            elif kind not in allowed:
                return None
        elif signature >> 16 == 0xffff or mode is None:
            return None
        offset += 16
    if not active_for_marker: return None
    # A partial control marker cannot certify the final cycle boundary.
    if len(blob) != end and (len(blob)-end < 4 or struct.unpack_from('<I', blob, end)[0] >> 16 == 0xffff):
        return None
    candidates = [m[0] for m in markers if m[1] == first_flag]
    if not candidates: return None
    boundary = candidates[-1]
    if error_offset < boundary or any(pos >= boundary for pos in sensitive):
        return None
    return boundary
