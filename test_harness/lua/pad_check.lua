-- Task 4.1: the controller byte that the ROM reads each frame must equal the recording line of that frame.
-- Run with a recording (REC is defined). The spike ROM stores each joypad read in t_pad and counts the reads in
-- t_pad_reads, once per frame of its frame loop while t_pad_mode is non-zero.
local FIRST = 12            -- the frame loop starts at frame 10 (after the C runtime cleared RAM); judge from here
local hash, mismatches, first_bad, reads_missed = 0, 0, nil, 0
local last_reads = nil

at_frame(10, function()
  wr8("t_pad_mode", 1)
  wr8("t_frame_mode", 1)
end)

on_frame(function(f)
  if f < FIRST then return end
  local pad, reads = rd8("t_pad"), rd8("t_pad_reads")
  if last_reads ~= nil and (reads - last_reads) % 256 ~= 1 then reads_missed = reads_missed + 1 end
  last_reads = reads
  if pad ~= REC[f] then
    mismatches = mismatches + 1
    if first_bad == nil then first_bad = string.format("frame %d: ROM read 0x%02X, recording has 0x%02X", f, pad, REC[f] or 0) end
  end
  -- per-frame state hash (FNV-1a style mix of the frame number, the controller byte and the read counter)
  hash = ((hash ~ f) * 16777619 + pad * 257 + reads) % 4294967296
  if f == #REC then
    expect_true("ROM read the recorded controller state on every frame", mismatches == 0,
                (first_bad or "") .. " (" .. mismatches .. " frames differ)")
    expect_eq("the ROM read the controller once per frame", reads_missed, 0)
    info("state_hash", hash)
    finish()
    return true
  end
end)
