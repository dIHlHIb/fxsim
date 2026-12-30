function mdl = build()
%BUILD Creates the rail shock tracker model and returns its name.
%   Root ports: Inport 1 Motion, Outport 1 Crest, Outport 2 Balance.
%   All arithmetic inside the MATLAB Function block is exact integer
%   arithmetic in units of 1/16 mm/s (the fixed-point grid of Motion).

mdl = 'RailShockTracker';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
open_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.001953125', 'StopTime', 'inf');
set_param(mdl, 'SaveOutput', 'off', 'SignalLogging', 'off');

% ---- root Inport -------------------------------------------------------
inBlk = [mdl '/Motion'];
add_block('simulink/Sources/In1', inBlk, 'Position', [30 60 60 74]);
set_param(inBlk, 'OutDataTypeStr', 'fixdt(1,10,4)', 'PortDimensions', '2', ...
    'SampleTime', '0.001953125', 'Port', '1');

% ---- MATLAB Function block --------------------------------------------
fcnBlk = [mdl '/ShockTracker'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnBlk, ...
    'Position', [130 40 290 110]);

rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnBlk);
chart.Script = [ ...
    'function [Crest, Balance] = ShockTracker(Motion)' newline ...
    '%#codegen' newline ...
    'persistent pv pc' newline ...
    'if isempty(pv)' newline ...
    '    pv = zeros(2,1);' newline ...
    '    pc = zeros(2,1);' newline ...
    'end' newline ...
    'vi = round(double(Motion) * 16);' newline ...
    'd = abs(vi - pv);' newline ...
    's = min(d, 640);' newline ...
    'f = floor(7 * pc / 8);' newline ...
    'nc = max(s, f);' newline ...
    'pv = vi;' newline ...
    'pc = nc;' newline ...
    'Crest = nc / 16;' newline ...
    'Balance = (nc(1) - nc(2)) / 16;' newline ...
    'end' newline];

ins = chart.find('-isa', 'Stateflow.Data', 'Scope', 'Input');
outs = chart.find('-isa', 'Stateflow.Data', 'Scope', 'Output');
for i = 1:numel(ins)
    if strcmp(ins(i).Name, 'Motion')
        ins(i).DataType = 'fixdt(1,10,4)';
        ins(i).Props.Array.Size = '2';
    end
end
for i = 1:numel(outs)
    if strcmp(outs(i).Name, 'Crest')
        outs(i).Props.Array.Size = '2';
    elseif strcmp(outs(i).Name, 'Balance')
        outs(i).Props.Array.Size = '1';
    end
end

% ---- Data Type Conversion (exact: values are multiples of 1/16) ------
dcC = [mdl '/ToCrestType'];
add_block('simulink/Signal Attributes/Data Type Conversion', dcC, ...
    'Position', [310 40 360 60]);
set_param(dcC, 'OutDataTypeStr', 'fixdt(0,10,4)', 'RndMeth', 'Floor', ...
    'SaturateOnIntegerOverflow', 'off');
dcB = [mdl '/ToBalanceType'];
add_block('simulink/Signal Attributes/Data Type Conversion', dcB, ...
    'Position', [310 110 360 130]);
set_param(dcB, 'OutDataTypeStr', 'fixdt(1,11,4)', 'RndMeth', 'Floor', ...
    'SaturateOnIntegerOverflow', 'off');

% ---- root Outports -----------------------------------------------------
cBlk = [mdl '/Crest'];
add_block('simulink/Sinks/Out1', cBlk, 'Position', [420 40 450 54]);
set_param(cBlk, 'OutDataTypeStr', 'fixdt(0,10,4)', 'PortDimensions', '2', 'SampleTime', '0.001953125', 'Port', '1');

bBlk = [mdl '/Balance'];
add_block('simulink/Sinks/Out1', bBlk, 'Position', [420 120 450 134]);
set_param(bBlk, 'OutDataTypeStr', 'fixdt(1,11,4)', 'PortDimensions', '1', 'SampleTime', '0.001953125', 'Port', '2');

% ---- wiring ------------------------------------------------------------
add_line(mdl, 'Motion/1', 'ShockTracker/1');
add_line(mdl, 'ShockTracker/1', 'ToCrestType/1');
add_line(mdl, 'ToCrestType/1', 'Crest/1');
add_line(mdl, 'ShockTracker/2', 'ToBalanceType/1');
add_line(mdl, 'ToBalanceType/1', 'Balance/1');

end
