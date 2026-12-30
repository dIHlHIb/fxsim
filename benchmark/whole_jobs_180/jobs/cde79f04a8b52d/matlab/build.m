function mdl = build()
% BUILD  Two-axis lens registration (Across, Along) as a discrete model.
%   Bilinear interpolation of the two table-based corrections over
%   Zoom (fixdt(0,8,6)) and Focus (fixdt(0,6,5)), with no state and no latency.
%   Outputs are fixdt(1,10,7) (W = 10 for both ports): 20 bits per tick total.
%   Internal arithmetic is double, which is exact for every legal input.
%   The model is created in memory and its name is returned loaded.

Ts = 0.015625;
mdl = 'lens_registration';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
open_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', num2str(Ts), 'SolverMode', 'SingleTasking');

outT = 'fixdt(1,10,7)';
inZ  = 'fixdt(0,8,6)';
inF  = 'fixdt(0,6,5)';

% ---- root inports -------------------------------------------------------
pZ = [mdl '/Zoom'];
add_block('simulink/Sources/In1', pZ, 'Port', '1', 'Position', [30 40 60 54]);
set_param(pZ, 'OutDataTypeStr', inZ, 'SampleTime', num2str(Ts), ...
    'PortDimensions', '1', 'BusOutputAsStruct', 'off');

pF = [mdl '/Focus'];
add_block('simulink/Sources/In1', pF, 'Port', '2', 'Position', [30 140 60 154]);
set_param(pF, 'OutDataTypeStr', inF, 'SampleTime', num2str(Ts), ...
    'PortDimensions', '1');

% ---- combinational lens map (MATLAB Function block, no state) -----------
fb = [mdl '/LensMap'];
add_block('simulink/User-Defined Functions/MATLAB Function', fb, ...
    'Position', [130 50 250 150]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', fb);
ch.Script = strjoin({
    'function [Across, Along] = LensMap(Zoom, Focus)'
    '%#codegen'
    '% Exact bilinear interpolation of the two correction tables.'
    '% Row 1 = Focus 0, row 2 = Focus 1; columns = Zoom 0, 1, 2.'
    'Ta = [-1.5, 0.25, 1.75; -0.125, -1.25, 2.625];'
    'Tl = [0.5, -0.75, 0.125; 1.75, 0.125, -2.25];'
    'z = double(Zoom);'
    'f = double(Focus);'
    'i = min(floor(z), 1);'
    't = z - i;'
    'c = i + 1;'
    'a0 = Ta(1,c) + (Ta(1,c+1) - Ta(1,c))*t;'
    'a1 = Ta(2,c) + (Ta(2,c+1) - Ta(2,c))*t;'
    'l0 = Tl(1,c) + (Tl(1,c+1) - Tl(1,c))*t;'
    'l1 = Tl(2,c) + (Tl(2,c+1) - Tl(2,c))*t;'
    'Across = (1 - f)*a0 + f*a1;'
    'Along  = (1 - f)*l0 + f*l1;'
    'end'}, newline);

add_line(mdl, 'Zoom/1', 'LensMap/1');
add_line(mdl, 'Focus/1', 'LensMap/2');

% ---- output quantisers and root outports --------------------------------
qA = [mdl '/QuantAcross'];
add_block('simulink/Signal Attributes/Data Type Conversion', qA, ...
    'Position', [300 50 340 80]);
set_param(qA, 'OutDataTypeStr', outT, 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');

qL = [mdl '/QuantAlong'];
add_block('simulink/Signal Attributes/Data Type Conversion', qL, ...
    'Position', [300 130 340 160]);
set_param(qL, 'OutDataTypeStr', outT, 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');

oA = [mdl '/Across'];
add_block('simulink/Sinks/Out1', oA, 'Port', '1', 'Position', [400 50 430 64]);
set_param(oA, 'OutDataTypeStr', outT, 'SampleTime', num2str(Ts));

oL = [mdl '/Along'];
add_block('simulink/Sinks/Out1', oL, 'Port', '2', 'Position', [400 130 430 144]);
set_param(oL, 'OutDataTypeStr', outT, 'SampleTime', num2str(Ts));

add_line(mdl, 'LensMap/1', 'QuantAcross/1');
add_line(mdl, 'LensMap/2', 'QuantAlong/1');
add_line(mdl, 'QuantAcross/1', 'Across/1');
add_line(mdl, 'QuantAlong/1', 'Along/1');

set_param(mdl, 'SimulationCommand', 'update');
end
