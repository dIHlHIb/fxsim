function name = build()
%BUILD Construct the web tension trim model and return its name.
%   Discrete fixed-step model, period 0.25 s, no test stimulus.
%
%   Recurrence (all values in N, exact dyadic arithmetic in double):
%     resid = reference - reading - drive_prev
%     trim  = clamp(floor(64*(trim_prev + resid/2))/64, -319/64, 319/64)
%     q     = clamp(floor(4*trim + 1/2), -12, 12)     % nearest 1/4 N, ties up
%     drive = q/4
%   Stored-word outputs: trim = fixdt(1,11,6), drive = fixdt(1,7,2).

name = 'web_tension_trim';
if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
mdl = name;

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25');

T = '0.25';

% ---- root inports ---------------------------------------------------------
inRef = add_inport(mdl, 'reference', 1, 'fixdt(1,12,6)', T);
inRead = add_inport(mdl, 'reading', 2, 'fixdt(1,12,6)', T);

refD = add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/reference_double']);
set_param(refD, 'OutDataTypeStr', 'double', 'SampleTime', T);
readD = add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/reading_double']);
set_param(readD, 'OutDataTypeStr', 'double', 'SampleTime', T);
add_line(mdl, [inRef.name '/1'], 'reference_double/1');
add_line(mdl, [inRead.name '/1'], 'reading_double/1');

% ---- trim path --------------------------------------------------------------
sumR = add_block('simulink/Math Operations/Sum', [mdl '/residual']);
set_param(sumR, 'Inputs', '+--', 'SampleTime', T);
add_line(mdl, 'reference_double/1', 'residual/1');
add_line(mdl, 'reading_double/1', 'residual/2');

halfG = add_block('simulink/Math Operations/Gain', [mdl '/half_residual']);
set_param(halfG, 'Gain', '0.5', 'SampleTime', T);
add_line(mdl, 'residual/1', 'half_residual/1');

sumT = add_block('simulink/Math Operations/Sum', [mdl '/trim_sum']);
set_param(sumT, 'Inputs', '++', 'SampleTime', T);
add_line(mdl, 'half_residual/1', 'trim_sum/1');

toW = add_block('simulink/Math Operations/Gain', [mdl '/to_units_1_64']);
set_param(toW, 'Gain', '64', 'SampleTime', T);
add_line(mdl, 'trim_sum/1', 'to_units_1_64/1');

flr = add_block('simulink/Math Operations/Rounding Function', [mdl '/round_down']);
set_param(flr, 'Operator', 'floor', 'SampleTime', T);
add_line(mdl, 'to_units_1_64/1', 'round_down/1');

fromW = add_block('simulink/Math Operations/Gain', [mdl '/from_units_1_64']);
set_param(fromW, 'Gain', '1/64', 'SampleTime', T);
add_line(mdl, 'round_down/1', 'from_units_1_64/1');

satT = add_block('simulink/Discontinuities/Saturation', [mdl '/trim_limit']);
set_param(satT, 'UpperLimit', '319/64', 'LowerLimit', '-319/64', 'SampleTime', T);
add_line(mdl, 'from_units_1_64/1', 'trim_limit/1');

dlyT = add_block('simulink/Discrete/Unit Delay', [mdl '/trim_previous']);
set_param(dlyT, 'InitialCondition', '0', 'SampleTime', T);
add_line(mdl, 'trim_limit/1', 'trim_previous/1');
add_line(mdl, 'trim_previous/1', 'trim_sum/2');

% ---- drive path -------------------------------------------------------------
toQ = add_block('simulink/Math Operations/Gain', [mdl '/to_quarter_units']);
set_param(toQ, 'Gain', '4', 'SampleTime', T);
add_line(mdl, 'trim_limit/1', 'to_quarter_units/1');

biasQ = add_block('simulink/Math Operations/Bias', [mdl '/add_half']);
set_param(biasQ, 'Bias', '0.5');
add_line(mdl, 'to_quarter_units/1', 'add_half/1');

flrQ = add_block('simulink/Math Operations/Rounding Function', [mdl '/round_nearest_quarter']);
set_param(flrQ, 'Operator', 'floor', 'SampleTime', T);
add_line(mdl, 'add_half/1', 'round_nearest_quarter/1');

satD = add_block('simulink/Discontinuities/Saturation', [mdl '/drive_limit']);
set_param(satD, 'UpperLimit', '12', 'LowerLimit', '-12', 'SampleTime', T);
add_line(mdl, 'round_nearest_quarter/1', 'drive_limit/1');

fromQ = add_block('simulink/Math Operations/Gain', [mdl '/from_quarter_units']);
set_param(fromQ, 'Gain', '0.25', 'SampleTime', T);
add_line(mdl, 'drive_limit/1', 'from_quarter_units/1');

dlyD = add_block('simulink/Discrete/Unit Delay', [mdl '/drive_previous']);
set_param(dlyD, 'InitialCondition', '0', 'SampleTime', T);
add_line(mdl, 'from_quarter_units/1', 'drive_previous/1');
add_line(mdl, 'drive_previous/1', 'residual/3');

% ---- root outports ----------------------------------------------------------
trimConv = add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/trim_fixed']);
set_param(trimConv, 'OutDataTypeStr', 'fixdt(1,11,6)', 'SampleTime', T);
add_line(mdl, 'trim_limit/1', 'trim_fixed/1');
add_outport(mdl, 'trim', 1, 'fixdt(1,11,6)', T, 'trim_fixed/1');

driveConv = add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/drive_fixed']);
set_param(driveConv, 'OutDataTypeStr', 'fixdt(1,7,2)', 'SampleTime', T);
add_line(mdl, 'from_quarter_units/1', 'drive_fixed/1');
add_outport(mdl, 'drive', 2, 'fixdt(1,7,2)', T, 'drive_fixed/1');

% Keep the model in memory only; nothing is written to disk.
end

function b = add_inport(mdl, nm, port, dt, T)
b = struct('name', nm);
add_block('simulink/Sources/In1', [mdl '/' nm]);
set_param([mdl '/' nm], 'Port', num2str(port), 'OutDataTypeStr', dt, ...
    'SampleTime', T, 'PortDimensions', '1');
end

function add_outport(mdl, nm, port, dt, T, src)
add_block('simulink/Sinks/Out1', [mdl '/' nm]);
set_param([mdl '/' nm], 'Port', num2str(port), 'OutDataTypeStr', dt, ...
    'SampleTime', T, 'PortDimensions', '1');
add_line(mdl, src, [nm '/1']);
end
