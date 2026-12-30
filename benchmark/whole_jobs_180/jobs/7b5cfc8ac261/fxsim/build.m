function name = build()
% Builds the dye batch model and returns its name. The model is left loaded.
%
% Arithmetic (A = dials(1)/1024, B = dials(2)/1024, dial words as fixdt(1,13,10)):
%   5A/8 and 5B/16 are exact in Gain (output fixdt(1,16,14)), then rounded to nearest
%   on the 1/512 grid (fixdt(1,15,9), 8 carrier words).  Each rounding error is at most
%   1/1024 (4 carrier words); the balance 1 - s1 - s2 is exact on the same grid and
%   its error is at most 8 carrier words.  Shares are then converted to fixdt(1,15,12).
%   Widths are u = v = r = 12 (fixdt(1,8,2), value 12); 36 bits charged, limit 37.
%   The model has no state and no test stimulus; root ports: dials, shares, widths.

name = 'dye_batch_model';
if bdIsLoaded(name)
    close_system(name, 0);
end
load_system('simulink');
new_system(name);

set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625', 'StartTime', '0');

P = @(s) [name '/' s];

% root ports
add_block('simulink/Sources/In1', P('dials'), 'Port', '1', ...
    'PortDimensions', '2', 'OutDataTypeStr', 'fixdt(1,13,10)', ...
    'SampleTime', '0.0625', 'Interpolate', 'off');

% shares path
add_block('simulink/Math Operations/Gain', P('scale'), ...
    'Gain', '[0.625 0.3125]', 'ParamDataTypeStr', 'fixdt(1,8,4)', ...
    'OutDataTypeStr', 'fixdt(1,16,14)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Attributes/Data Type Conversion', P('grid'), ...
    'OutDataTypeStr', 'fixdt(1,15,9)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Signal Routing/Demux', P('split'), 'Outputs', '2');
add_block('simulink/Sources/Constant', P('one'), 'Value', '1', ...
    'OutDataTypeStr', 'fixdt(1,15,9)', 'SampleTime', '0.0625');
add_block('simulink/Math Operations/Sum', P('balance'), 'Inputs', '+--', ...
    'AccumDataTypeStr', 'fixdt(1,15,9)', 'OutDataTypeStr', 'fixdt(1,15,9)');
add_block('simulink/Signal Routing/Mux', P('mixShares'), 'Inputs', '3');
add_block('simulink/Signal Attributes/Data Type Conversion', P('sharesQ'), ...
    'OutDataTypeStr', 'fixdt(1,15,12)', 'RndMeth', 'Nearest', ...
    'SaturateOnIntegerOverflow', 'on');
add_block('simulink/Sinks/Out1', P('shares'), 'Port', '1');

% widths path (constants, periodic so they are logged at every tick)
for k = 1:3
    add_block('simulink/Sources/Constant', P(sprintf('w%d', k)), 'Value', '12', ...
        'OutDataTypeStr', 'fixdt(1,8,2)', 'SampleTime', '0.0625');
end
add_block('simulink/Signal Routing/Mux', P('mixWidths'), 'Inputs', '3');
add_block('simulink/Sinks/Out1', P('widths'), 'Port', '2');

% wiring
add_line(name, 'dials/1', 'scale/1', 'autorouting', 'on');
add_line(name, 'scale/1', 'grid/1', 'autorouting', 'on');
add_line(name, 'grid/1', 'split/1', 'autorouting', 'on');
add_line(name, 'one/1', 'balance/1', 'autorouting', 'on');
add_line(name, 'split/1', 'balance/2', 'autorouting', 'on');
add_line(name, 'split/2', 'balance/3', 'autorouting', 'on');
add_line(name, 'split/1', 'mixShares/1', 'autorouting', 'on');
add_line(name, 'split/2', 'mixShares/2', 'autorouting', 'on');
add_line(name, 'balance/1', 'mixShares/3', 'autorouting', 'on');
add_line(name, 'mixShares/1', 'sharesQ/1', 'autorouting', 'on');
add_line(name, 'sharesQ/1', 'shares/1', 'autorouting', 'on');
add_line(name, 'w1/1', 'mixWidths/1', 'autorouting', 'on');
add_line(name, 'w2/1', 'mixWidths/2', 'autorouting', 'on');
add_line(name, 'w3/1', 'mixWidths/3', 'autorouting', 'on');
add_line(name, 'mixWidths/1', 'widths/1', 'autorouting', 'on');
end
