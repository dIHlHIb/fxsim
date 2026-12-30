function mdl = build()
% Builds the pressure-frame encoder model in memory and returns its name.
% Transmitted word length W = 10 (signed, I = 5 integer bits, F = 5 fractional bits).
% Payload port is the fixdt(1,15,0) container holding the 10-bit code;
% lengthBits carries W = 10. Frame cost 2*10 + 5 = 25 bits (budget 25).
% Per tick: d = raw - 1952; x = 5*d (1/512 kPa units); clip x to +-15.5 kPa
% (+-7936); code = round(x/16) with ties toward +inf = floor((x+8)/16);
% saturate to the signed 10-bit range [-512, 511]; lengthBits = 10.
mdl = 'pressure_frame_enc';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StartTime', '0', 'SolverMode', 'SingleTasking');

% Root inport
ip = add_block('simulink/Sources/In1', [mdl '/raw']);
set_param(ip, 'OutDataTypeStr', 'fixdt(0,12,0)', 'SampleTime', '0.125', ...
    'PortDimensions', '1');

% Core logic (memoryless, same tick)
fc = add_block('simulink/User-Defined Functions/MATLAB Function', [mdl '/calib']);
script = strjoin({ ...
    'function [payload, lengthBits] = calib(raw)', ...
    'd = double(raw) - 1952;', ...
    'x = 5 * d;', ...
    'x = min(max(x, -7936), 7936);', ...
    'c = floor((x + 8) / 16);', ...
    'c = min(max(c, -512), 511);', ...
    'payload = fi(c, 1, 15, 0);', ...
    'lengthBits = fi(10, 0, 5, 0);'}, newline);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', [mdl '/calib']);
ch.Script = script;
dRaw = ch.find('-isa', 'Stateflow.Data', 'Name', 'raw');
dPay = ch.find('-isa', 'Stateflow.Data', 'Name', 'payload');
dLen = ch.find('-isa', 'Stateflow.Data', 'Name', 'lengthBits');
dRaw.DataType = 'fixdt(0,12,0)';
dPay.DataType = 'fixdt(1,15,0)';
dLen.DataType = 'fixdt(0,5,0)';

% Root outports
op1 = add_block('simulink/Sinks/Out1', [mdl '/payload']);
set_param(op1, 'OutDataTypeStr', 'fixdt(1,15,0)', 'SampleTime', '0.125', ...
    'PortDimensions', '1');
op2 = add_block('simulink/Sinks/Out1', [mdl '/lengthBits']);
set_param(op2, 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', '0.125', ...
    'PortDimensions', '1');

add_line(mdl, 'raw/1', 'calib/1');
add_line(mdl, 'calib/1', 'payload/1');
add_line(mdl, 'calib/2', 'lengthBits/1');
end
