function mdl = build()
% Downlink selector, one stateless evaluation per tick.
%   east, west : fixdt(1,9,2) dB readings
%   site       : fixdt(0,3,0)  0 = none, 1 = east, 2 = west
%   margin     : fixdt(1,9,2)  selected reading, or -64 when site = 0
mdl = 'downlink_select';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.0625');

fx = 'fixdt(1,9,2)';
% Root inports
in1 = [mdl '/east'];
in2 = [mdl '/west'];
add_block('simulink/Sources/In1', in1, 'Port', '1', 'Position', [30 40 60 54]);
add_block('simulink/Sources/In1', in2, 'Port', '2', 'Position', [30 140 60 154]);
set_param(in1, 'OutDataTypeStr', fx, 'PortDimensions', '1', 'SampleTime', '0.0625');
set_param(in2, 'OutDataTypeStr', fx, 'PortDimensions', '1', 'SampleTime', '0.0625');

% Decision logic (MATLAB Function block)
fcnBlk = [mdl '/select_downlink'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnBlk, ...
    'Position', [130 50 280 150]);
rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnBlk);
ch.Script = [ ...
'function [site, margin] = select_downlink(east, west) %#codegen', newline, ...
'% Inputs are exact dyadic values (2 fractional bits), so double math is exact.', newline, ...
'e = double(east);', newline, ...
'w = double(west);', newline, ...
'qE = (e >= -6);', newline, ...
'qW = (w >= -6);', newline, ...
'if ~qE && ~qW', newline, ...
'    site = 0;', newline, ...
'    margin = -64;', newline, ...
'elseif qW && (~qE || (w - e) >= 2.25)', newline, ...
'    site = 2;', newline, ...
'    margin = w;', newline, ...
'else', newline, ...
'    site = 1;', newline, ...
'    margin = e;', newline, ...
'end', newline];
dEast = ch.find('-isa', 'Stateflow.Data', 'Name', 'east');
dWest = ch.find('-isa', 'Stateflow.Data', 'Name', 'west');
dSite = ch.find('-isa', 'Stateflow.Data', 'Name', 'site');
dMarg = ch.find('-isa', 'Stateflow.Data', 'Name', 'margin');
dEast.DataType = fx;
dWest.DataType = fx;
dSite.DataType = 'double';
dMarg.DataType = 'double';

% Conversions to the output word types (values 0,1,2 and -64..63.75 are exact)
cvS = [mdl '/to_site'];
cvM = [mdl '/to_margin'];
dtc = 'simulink/Signal Attributes/Data Type Conversion';
add_block(dtc, cvS, 'Position', [400 50 440 80]);
add_block(dtc, cvM, 'Position', [400 130 440 160]);
set_param(cvS, 'OutDataTypeStr', 'fixdt(0,3,0)');
set_param(cvM, 'OutDataTypeStr', fx);

% Root outports
out1 = [mdl '/site'];
out2 = [mdl '/margin'];
add_block('simulink/Sinks/Out1', out1, 'Port', '1', 'Position', [500 50 530 64]);
add_block('simulink/Sinks/Out1', out2, 'Port', '2', 'Position', [500 140 530 154]);
set_param(out1, 'SampleTime', '0.0625');
set_param(out2, 'SampleTime', '0.0625');

% Wiring
add_line(mdl, 'east/1', 'select_downlink/1');
add_line(mdl, 'west/1', 'select_downlink/2');
add_line(mdl, 'select_downlink/1', 'to_site/1');
add_line(mdl, 'select_downlink/2', 'to_margin/1');
add_line(mdl, 'to_site/1', 'site/1');
add_line(mdl, 'to_margin/1', 'margin/1');
end
