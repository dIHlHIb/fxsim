function mdl = build()
% Three-axis magnetic probe encoder.
% Pure combinational discrete model, one sample per tick (Ts = 1/128 s).
% All targets are multiples of 1/4096 and are evaluated in exact integer
% arithmetic (held exactly in double), then rounded to the output grids:
%   Flux   : fixdt(1,11,6)  -> step 1/64  (round to nearest, error <= 1/128)
%   Spread : fixdt(0,10,5)  -> step 1/32  (round to nearest, error <= 1/64)
% Cost: 3*11 + 10 = 43 bits per tick.

mdl = 'probe_encoder';
Ts = '0.0078125';

if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts);

% ---- root inports
in1 = [mdl '/Bridge'];
add_block('simulink/Sources/In1', in1, 'Position', [30 60 60 74]);
set_param(in1, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,11,7)', ...
    'PortDimensions', '3', 'SampleTime', Ts);

in2 = [mdl '/Thermal'];
add_block('simulink/Sources/In1', in2, 'Position', [30 160 60 174]);
set_param(in2, 'Port', '2', 'OutDataTypeStr', 'fixdt(1,9,4)', ...
    'PortDimensions', '1', 'SampleTime', Ts);

% ---- encoder (MATLAB Function block)
enc = [mdl '/Encode'];
add_block('simulink/User-Defined Functions/MATLAB Function', enc, ...
    'Position', [150 60 290 190]);

nl = char(10);
code = strjoin({ ...
 'function [Flux, Spread] = Encode(Bridge, Thermal)', ...
 'A = double(Bridge(1)) * 128;', ...
 'B = double(Bridge(2)) * 128;', ...
 'C = double(Bridge(3)) * 128;', ...
 'T = double(Thermal) * 16;', ...
 'NX = 29*A + 3*B - 2*C - 8*T + 512;', ...
 'NY = -4*A + 31*B + C + 16*T - 1024;', ...
 'NZ = 2*A - 3*B + 33*C - 24*T + 256;', ...
 'N = [NX; NY; NZ];', ...
 'Flux = floor((N + 32) / 64) / 64;', ...
 'D = max(N) - min(N);', ...
 'Spread = floor((D + 64) / 128) / 32;', ...
 'end'}, nl);

rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', enc);
ch.Script = code;

% ---- conversions to the exact output grids (values already on-grid)
tf = [mdl '/ToFlux'];
add_block('simulink/Signal Attributes/Data Type Conversion', tf, ...
    'Position', [340 60 380 80]);
set_param(tf, 'OutDataTypeStr', 'fixdt(1,11,6)');

ts = [mdl '/ToSpread'];
add_block('simulink/Signal Attributes/Data Type Conversion', ts, ...
    'Position', [340 150 380 170]);
set_param(ts, 'OutDataTypeStr', 'fixdt(0,10,5)');

% ---- root outports
out1 = [mdl '/Flux'];
add_block('simulink/Sinks/Out1', out1, 'Position', [440 60 470 74]);
set_param(out1, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,11,6)', ...
    'PortDimensions', '3', 'SampleTime', Ts);

out2 = [mdl '/Spread'];
add_block('simulink/Sinks/Out1', out2, 'Position', [440 150 470 164]);
set_param(out2, 'Port', '2', 'OutDataTypeStr', 'fixdt(0,10,5)', ...
    'PortDimensions', '1', 'SampleTime', Ts);

% ---- wiring
add_line(mdl, 'Bridge/1', 'Encode/1');
add_line(mdl, 'Thermal/1', 'Encode/2');
add_line(mdl, 'Encode/1', 'ToFlux/1');
add_line(mdl, 'ToFlux/1', 'Flux/1');
add_line(mdl, 'Encode/2', 'ToSpread/1');
add_line(mdl, 'ToSpread/1', 'Spread/1');

set_param(mdl, 'SimulationCommand', 'update');
end
