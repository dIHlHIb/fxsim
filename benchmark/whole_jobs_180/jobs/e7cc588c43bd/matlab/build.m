function name = build()
% Open-mic interlock: permit = 0 when noise >= 7; permit = 1 when noise <= 3
% and arm > 0; otherwise permit holds its previous value (initially 0).
% Model contains only root ports and ordinary discrete blocks; no stimulus.
name = 'open_mic_interlock';
if bdIsLoaded(name)
    close_system(name, 0);
end
Ts = '0.03125';
new_system(name);
set_param(name, 'Solver', 'FixedStepDiscrete', 'FixedStep', Ts, ...
    'StartTime', '0', 'StopTime', '10', 'SaveOutput', 'on', ...
    'SaveFormat', 'Dataset', 'ReturnWorkspaceOutputs', 'off');
sys = name;

% Root inports
add_block('simulink/Sources/In1', [sys '/noise'], 'Position', [30 40 60 54]);
set_param([sys '/noise'], 'OutDataTypeStr', 'fixdt(0,12,5)', ...
    'SampleTime', Ts, 'PortDimensions', '1');
add_block('simulink/Sources/In1', [sys '/arm'], 'Position', [30 140 60 154]);
set_param([sys '/arm'], 'OutDataTypeStr', 'fixdt(0,8,1)', ...
    'SampleTime', Ts, 'PortDimensions', '1');

% Threshold tests (exact on the fixed-point inputs)
add_block('simulink/Logic and Bit Operations/Compare To Constant', [sys '/noise_ge_7'], ...
    'Position', [120 30 180 60]);
set_param([sys '/noise_ge_7'], 'relop', '>=', 'const', '7');
add_block('simulink/Logic and Bit Operations/Compare To Constant', [sys '/noise_le_3'], ...
    'Position', [120 70 180 100]);
set_param([sys '/noise_le_3'], 'relop', '<=', 'const', '3');
add_block('simulink/Logic and Bit Operations/Compare To Constant', [sys '/arm_gt_0'], ...
    'Position', [120 140 180 170]);
set_param([sys '/arm_gt_0'], 'relop', '>', 'const', '0');

% Logic
add_block('simulink/Logic and Bit Operations/Logical Operator', [sys '/set_and'], ...
    'Position', [230 80 270 110]);
set_param([sys '/set_and'], 'Operator', 'AND', 'Inputs', '2');
add_block('simulink/Logic and Bit Operations/Logical Operator', [sys '/not_clr'], ...
    'Position', [230 25 270 50]);
set_param([sys '/not_clr'], 'Operator', 'NOT');
add_block('simulink/Logic and Bit Operations/Logical Operator', [sys '/hold_or'], ...
    'Position', [330 110 370 140]);
set_param([sys '/hold_or'], 'Operator', 'OR', 'Inputs', '2');
add_block('simulink/Logic and Bit Operations/Logical Operator', [sys '/next_and'], ...
    'Position', [410 50 450 80]);
set_param([sys '/next_and'], 'Operator', 'AND', 'Inputs', '2');

% State: previous permit, zero before tick 0
add_block('simulink/Discrete/Unit Delay', [sys '/permit_prev'], ...
    'Position', [330 180 370 210]);
set_param([sys '/permit_prev'], 'InitialCondition', '0', ...
    'SampleTime', Ts);

% Output conversion and root outport
add_block('simulink/Signal Attributes/Data Type Conversion', [sys '/to_permit'], ...
    'Position', [490 50 540 80]);
set_param([sys '/to_permit'], 'OutDataTypeStr', 'fixdt(0,8,2)');
add_block('simulink/Sinks/Out1', [sys '/permit'], 'Position', [590 50 620 64]);
set_param([sys '/permit'], 'SampleTime', Ts);

% Wiring
add_line(sys, 'noise/1', 'noise_ge_7/1', 'autorouting', 'on');
add_line(sys, 'noise/1', 'noise_le_3/1', 'autorouting', 'on');
add_line(sys, 'arm/1', 'arm_gt_0/1', 'autorouting', 'on');
add_line(sys, 'noise_ge_7/1', 'not_clr/1', 'autorouting', 'on');
add_line(sys, 'noise_le_3/1', 'set_and/1', 'autorouting', 'on');
add_line(sys, 'arm_gt_0/1', 'set_and/2', 'autorouting', 'on');
add_line(sys, 'set_and/1', 'hold_or/1', 'autorouting', 'on');
add_line(sys, 'permit_prev/1', 'hold_or/2', 'autorouting', 'on');
add_line(sys, 'hold_or/1', 'next_and/2', 'autorouting', 'on');
add_line(sys, 'not_clr/1', 'next_and/1', 'autorouting', 'on');
add_line(sys, 'next_and/1', 'permit_prev/1', 'autorouting', 'on');
add_line(sys, 'next_and/1', 'to_permit/1', 'autorouting', 'on');
add_line(sys, 'to_permit/1', 'permit/1', 'autorouting', 'on');

end
