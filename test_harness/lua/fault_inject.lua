-- Task 4.4: inject one fault into a run, to show that a failure is found at the frame where it was injected and that the same
-- seed reproduces it (docs/engineering-notes/task-04/4.4-shared-test-infrastructure.md).
-- Globals set before this script: FAULT_FRAME (the frame), FAULT_SYMBOL (a RAM symbol, 16 bit), FAULT_ADD (the number added).
-- Put it before the script that records the state (session_check.lua): the handlers of one frame run in the order they were added,
-- so the fault is in the state that is read at the end of frame FAULT_FRAME.
if FAULT_FRAME == nil or FAULT_SYMBOL == nil or FAULT_ADD == nil then
  expect_true("fault injection", false, "define FAULT_FRAME, FAULT_SYMBOL and FAULT_ADD before fault_inject.lua")
else
  at_frame(FAULT_FRAME, function() wr16(FAULT_SYMBOL, (rd16(FAULT_SYMBOL) + FAULT_ADD) & 0xFFFF) end)
end
