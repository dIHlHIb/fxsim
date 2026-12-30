function mdl = build()
%BUILD  Trim rack dispatch model (pure Simulink, no stimulus, no saved files).
%   Stored integers are in units of 1/8 cm. Sums/differences of the inputs are
%   exact in fixdt(1,14,3); all comparisons are exact.
mdl = 'trim_rack_dispatch';
if bdIsLoaded(mdl), close_system(mdl, 0); end
new_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25', 'StopTime', '10');

T13 = 'fixdt(1,13,3)';
TW  = 'fixdt(1,14,3)';   % exact internal width for differences / spares
TR  = 'fixdt(0,5,1)';

% ---- root inports -------------------------------------------------------
inNames = {'west','east','order'};
for i = 1:3
    b = [mdl '/' inNames{i}];
    add_block('simulink/Sources/In1', b, 'Position', [30 40+70*(i-1) 60 54+70*(i-1)]);
    set_param(b, 'OutDataTypeStr', T13, 'PortDimensions', '1', 'SampleTime', '0.25');
end

% ---- differences  dW = west - order, dE = east - order -------------------
add_sum(mdl, 'dW', [150 30 190 70], TW, '+-');
add_sum(mdl, 'dE', [150 100 190 140], TW, '+-');
add_line(mdl, 'west/1', 'dW/1');
add_line(mdl, 'order/1', 'dW/2');
add_line(mdl, 'east/1', 'dE/1');
add_line(mdl, 'order/1', 'dE/2');

% ---- qualification: d == 0 or d >= 1.5 ---------------------------------
add_const(mdl, 'zeroW', [120 200 140 216], TW, 0);
add_const(mdl, 'thr15', [120 230 140 246], TW, 1.5);
add_rel(mdl, 'eqW', [230 200 260 216], '==');
add_rel(mdl, 'geW', [230 230 260 246], '>=');
add_logic(mdl, 'qW', [290 210 320 236], 'OR', 2);
add_line(mdl, 'dW/1', 'eqW/1'); add_line(mdl, 'zeroW/1', 'eqW/2');
add_line(mdl, 'dW/1', 'geW/1'); add_line(mdl, 'thr15/1', 'geW/2');
add_line(mdl, 'eqW/1', 'qW/1'); add_line(mdl, 'geW/1', 'qW/2');

add_const(mdl, 'zeroE', [120 300 140 316], TW, 0);
add_const(mdl, 'thr15E', [120 330 140 346], TW, 1.5);
add_rel(mdl, 'eqE', [230 300 260 316], '==');
add_rel(mdl, 'geE', [230 330 260 346], '>=');
add_logic(mdl, 'qE', [290 310 320 336], 'OR', 2);
add_line(mdl, 'dE/1', 'eqE/1'); add_line(mdl, 'zeroE/1', 'eqE/2');
add_line(mdl, 'dE/1', 'geE/1'); add_line(mdl, 'thr15E/1', 'geE/2');
add_line(mdl, 'eqE/1', 'qE/1'); add_line(mdl, 'geE/1', 'qE/2');

% ---- choice: W iff qW and (not qE or dW < dE); E iff qE and not W --------
add_logic(mdl, 'notqE', [350 330 380 350], 'NOT', 1);
add_line(mdl, 'qE/1', 'notqE/1');
add_rel(mdl, 'ltWE', [350 200 380 216], '<');
add_line(mdl, 'dW/1', 'ltWE/1'); add_line(mdl, 'dE/1', 'ltWE/2');
add_logic(mdl, 'wOK', [400 230 430 260], 'OR', 2);
add_line(mdl, 'notqE/1', 'wOK/1'); add_line(mdl, 'ltWE/1', 'wOK/2');
add_logic(mdl, 'chooseW', [450 220 480 250], 'AND', 2);
add_line(mdl, 'qW/1', 'chooseW/1'); add_line(mdl, 'wOK/1', 'chooseW/2');
add_logic(mdl, 'notW', [450 300 480 320], 'NOT', 1);
add_line(mdl, 'chooseW/1', 'notW/1');
add_logic(mdl, 'chooseE', [500 300 530 330], 'AND', 2);
add_line(mdl, 'qE/1', 'chooseE/1'); add_line(mdl, 'notW/1', 'chooseE/2');

% ---- rack value (0/1/2 in fixdt(0,5,1)) ---------------------------------
add_const(mdl, 'rk1', [420 400 440 416], TR, 1);
add_const(mdl, 'rk2', [420 440 440 456], TR, 2);
add_const(mdl, 'rk0', [420 480 440 496], TR, 0);
add_switch(mdl, 'swRE', [560 420 580 460], TR);
add_line(mdl, 'rk2/1', 'swRE/1'); add_line(mdl, 'chooseE/1', 'swRE/2'); add_line(mdl, 'rk0/1', 'swRE/3');
add_switch(mdl, 'swRW', [620 380 640 420], TR);
add_line(mdl, 'rk1/1', 'swRW/1'); add_line(mdl, 'chooseW/1', 'swRW/2'); add_line(mdl, 'swRE/1', 'swRW/3');

% ---- spare value (remainder or 0) ---------------------------------------
add_const(mdl, 'sp0', [560 530 580 546], TW, 0);
add_switch(mdl, 'swSE', [560 500 580 540], TW);
add_line(mdl, 'dE/1', 'swSE/1'); add_line(mdl, 'chooseE/1', 'swSE/2'); add_line(mdl, 'sp0/1', 'swSE/3');
add_switch(mdl, 'swSW', [620 470 640 510], TW);
add_line(mdl, 'dW/1', 'swSW/1'); add_line(mdl, 'chooseW/1', 'swSW/2'); add_line(mdl, 'swSE/1', 'swSW/3');

% ---- conversion to output format and root outports ------------------------
add_dtc(mdl, 'cvRack', [680 380 720 420], TR);
add_dtc(mdl, 'cvSpare', [680 470 720 510], T13);
add_line(mdl, 'swRW/1', 'cvRack/1');
add_line(mdl, 'swSW/1', 'cvSpare/1');

outNames = {'rack','spare'};
srcs = {'cvRack','cvSpare'};
outTypes = {TR, T13};
for i = 1:2
    b = [mdl '/' outNames{i}];
    add_block('simulink/Sinks/Out1', b, 'Position', [780 40+70*(i-1) 810 54+70*(i-1)]);
    set_param(b, 'OutDataTypeStr', outTypes{i}, 'PortDimensions', '1', 'SampleTime', '0.25');
    add_line(mdl, [srcs{i} '/1'], [outNames{i} '/1']);
end

end

% ======================= local helpers ====================================
function add_sum(mdl, nm, pos, dt, signs)
b = [mdl '/' nm];
add_block('simulink/Math Operations/Sum', b, 'Position', pos);
set_param(b, 'Inputs', signs, 'OutDataTypeStr', dt, 'RndMeth', 'Floor', ...
    'SaturateOnIntegerOverflow', 'off');
end

function add_const(mdl, nm, pos, dt, val)
b = [mdl '/' nm];
add_block('simulink/Sources/Constant', b, 'Position', pos);
set_param(b, 'Value', num2str(val), 'OutDataTypeStr', dt, 'SampleTime', '-1');
end

function add_rel(mdl, nm, pos, op)
b = [mdl '/' nm];
add_block('simulink/Logic and Bit Operations/Relational Operator', b, 'Position', pos);
set_param(b, 'Operator', op, 'OutDataTypeStr', 'boolean');
end

function add_logic(mdl, nm, pos, op, nin)
b = [mdl '/' nm];
add_block('simulink/Logic and Bit Operations/Logical Operator', b, 'Position', pos);
set_param(b, 'Operator', op, 'Inputs', num2str(nin), 'OutDataTypeStr', 'boolean');
end

function add_switch(mdl, nm, pos, dt)
b = [mdl '/' nm];
add_block('simulink/Signal Routing/Switch', b, 'Position', pos);
set_param(b, 'OutDataTypeStr', dt);   % default criteria: u2 > Threshold, Threshold 0
end

function add_dtc(mdl, nm, pos, dt)
b = [mdl '/' nm];
add_block('simulink/Signal Attributes/Data Type Conversion', b, 'Position', pos);
set_param(b, 'OutDataTypeStr', dt, 'RndMeth', 'Floor');
end
