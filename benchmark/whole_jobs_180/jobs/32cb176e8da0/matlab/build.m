function mdl = build()
% Rail trolley joint-step recorder.
% Ports (root, in order): motion in; level, swing, levelBits, swingBits out.
%
% Per tick, with x_k the current reading and x_{k-1..k-3} the history (zeros
% before tick 0):
%   level target = (x_k + x_{k-1} + x_{k-2} + x_{k-3}) / 4
%   swing target = x_k - x_{k-3}
% Level is sent on a signed 7-bit grid of 1/8 mm (4 integer bits incl. sign),
% swing on a signed 7-bit grid of 1/4 mm (5 integer bits incl. sign).
% Rounding is nearest with halves toward +Inf, i.e. floor(t/step + 1/2).
% Total payload = 7 + 7 = 14 bits per tick (limit 15).
%   level error <= 1/16 mm, swing error <= 1/8 mm.
% All arithmetic is exact: inputs are multiples of 1/32 mm and every
% intermediate is a small dyadic rational held exactly in double.

mdl = 'rail_joint_step';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

Ts = '0.015625';
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts);

% --- root inports / outports -------------------------------------------
add_block('simulink/Sources/In1', [mdl '/motion'], 'Position', [30 100 60 114]);
set_param([mdl '/motion'], 'OutDataTypeStr', 'fixdt(1,8,5)', ...
    'SampleTime', Ts, 'PortDimensions', '1');

% --- history of motion (double, zero initial conditions) -----------------
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/toDouble'], ...
    'Position', [100 95 150 120]);
set_param([mdl '/toDouble'], 'OutDataTypeStr', 'double');

prev = {'toDouble'};
for k = 1:3
    nm = sprintf('z%d', k);
    add_block('simulink/Discrete/Unit Delay', [mdl '/' nm], ...
        'Position', [100+110*k 160 140+110*k 180]);
    set_param([mdl '/' nm], 'InitialCondition', '0', 'SampleTime', Ts);
    add_line(mdl, [prev{end} '/1'], [nm '/1'], 'autorouting', 'on');
    prev{end+1} = nm; %#ok<AGROW>
end
% prev = {toDouble, z1, z2, z3}: z1 = x_{k-1}, z2 = x_{k-2}, z3 = x_{k-3}

% --- level path ---------------------------------------------------------
add_block('simulink/Math Operations/Sum', [mdl '/sum4'], ...
    'Position', [400 90 430 150]);
set_param([mdl '/sum4'], 'Inputs', '++++');
add_line(mdl, 'toDouble/1', 'sum4/1', 'autorouting', 'on');
add_line(mdl, 'z1/1', 'sum4/2', 'autorouting', 'on');
add_line(mdl, 'z2/1', 'sum4/3', 'autorouting', 'on');
add_line(mdl, 'z3/1', 'sum4/4', 'autorouting', 'on');

add_block('simulink/Math Operations/Gain', [mdl '/x2'], 'Position', [470 100 500 120]);
set_param([mdl '/x2'], 'Gain', '2');
add_block('simulink/Math Operations/Bias', [mdl '/plusHalfL'], 'Position', [530 100 560 120]);
set_param([mdl '/plusHalfL'], 'Bias', '0.5');
add_block('simulink/Math Operations/Rounding Function', [mdl '/floorL'], ...
    'Position', [590 100 630 120]);
set_param([mdl '/floorL'], 'Operator', 'floor');
add_block('simulink/Math Operations/Gain', [mdl '/toMmL'], 'Position', [660 100 690 120]);
set_param([mdl '/toMmL'], 'Gain', '0.125');

add_line(mdl, 'sum4/1', 'x2/1', 'autorouting', 'on');
add_line(mdl, 'x2/1', 'plusHalfL/1', 'autorouting', 'on');
add_line(mdl, 'plusHalfL/1', 'floorL/1', 'autorouting', 'on');
add_line(mdl, 'floorL/1', 'toMmL/1', 'autorouting', 'on');

% --- swing path ---------------------------------------------------------
add_block('simulink/Math Operations/Sum', [mdl '/diff'], ...
    'Position', [400 200 430 240]);
set_param([mdl '/diff'], 'Inputs', '+-');
add_line(mdl, 'toDouble/1', 'diff/1', 'autorouting', 'on');
add_line(mdl, 'z3/1', 'diff/2', 'autorouting', 'on');

add_block('simulink/Math Operations/Gain', [mdl '/x4'], 'Position', [470 210 500 230]);
set_param([mdl '/x4'], 'Gain', '4');
add_block('simulink/Math Operations/Bias', [mdl '/plusHalfS'], 'Position', [530 210 560 230]);
set_param([mdl '/plusHalfS'], 'Bias', '0.5');
add_block('simulink/Math Operations/Rounding Function', [mdl '/floorS'], ...
    'Position', [590 210 630 230]);
set_param([mdl '/floorS'], 'Operator', 'floor');
add_block('simulink/Math Operations/Gain', [mdl '/toMmS'], 'Position', [660 210 690 230]);
set_param([mdl '/toMmS'], 'Gain', '0.25');

add_line(mdl, 'diff/1', 'x4/1', 'autorouting', 'on');
add_line(mdl, 'x4/1', 'plusHalfS/1', 'autorouting', 'on');
add_line(mdl, 'plusHalfS/1', 'floorS/1', 'autorouting', 'on');
add_line(mdl, 'floorS/1', 'toMmS/1', 'autorouting', 'on');

% --- bit-width indicators (constants, 7 bits each) ----------------------
add_block('simulink/Sources/Constant', [mdl '/levelBitsC'], 'Position', [400 300 430 320]);
set_param([mdl '/levelBitsC'], 'Value', '7', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'SampleTime', Ts);
add_block('simulink/Sources/Constant', [mdl '/swingBitsC'], 'Position', [400 340 430 360]);
set_param([mdl '/swingBitsC'], 'Value', '7', 'OutDataTypeStr', 'fixdt(0,5,0)', ...
    'SampleTime', Ts);

% --- outports -----------------------------------------------------------
add_block('simulink/Sinks/Out1', [mdl '/level'], 'Position', [760 100 790 114]);
set_param([mdl '/level'], 'OutDataTypeStr', 'fixdt(1,13,7)', 'PortDimensions', '1');
add_block('simulink/Sinks/Out1', [mdl '/swing'], 'Position', [760 210 790 224]);
set_param([mdl '/swing'], 'OutDataTypeStr', 'fixdt(1,13,7)', 'PortDimensions', '1');
add_block('simulink/Sinks/Out1', [mdl '/levelBits'], 'Position', [480 300 510 314]);
set_param([mdl '/levelBits'], 'OutDataTypeStr', 'fixdt(0,5,0)', 'PortDimensions', '1');
add_block('simulink/Sinks/Out1', [mdl '/swingBits'], 'Position', [480 340 510 354]);
set_param([mdl '/swingBits'], 'OutDataTypeStr', 'fixdt(0,5,0)', 'PortDimensions', '1');

% explicit casts onto the declared output words (values are exact on grid)
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/castL'], ...
    'Position', [700 100 740 120]);
set_param([mdl '/castL'], 'OutDataTypeStr', 'fixdt(1,13,7)');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/castS'], ...
    'Position', [700 210 740 230]);
set_param([mdl '/castS'], 'OutDataTypeStr', 'fixdt(1,13,7)');
add_line(mdl, 'toMmL/1', 'castL/1', 'autorouting', 'on');
add_line(mdl, 'toMmS/1', 'castS/1', 'autorouting', 'on');
add_line(mdl, 'castL/1', 'level/1', 'autorouting', 'on');
add_line(mdl, 'castS/1', 'swing/1', 'autorouting', 'on');
add_line(mdl, 'levelBitsC/1', 'levelBits/1', 'autorouting', 'on');
add_line(mdl, 'swingBitsC/1', 'swingBits/1', 'autorouting', 'on');

% motion input feeds the conversion block
add_line(mdl, 'motion/1', 'toDouble/1', 'autorouting', 'on');
end
