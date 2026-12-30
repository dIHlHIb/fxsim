function mdl = build()
%BUILD Construct the ice-draft echo-spike rejection model in memory.
%   Returns the name of the loaded Simulink model.
%
%   Each tick: window = [echo(k); echo(k-1); echo(k-2); echo(k-3)] (zeros
%   before time zero). One maximum and one minimum are removed; the mean of
%   the remaining two is rounded to the nearest 1/64 m, ties toward +Inf.

mdl = 'IceDraftDespike';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
load_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25');

% ---- root inport: echo ----
inBlk = [mdl '/echo'];
add_block('simulink/Sources/In1', inBlk, 'Position', [30 60 60 74]);
set_param(inBlk, 'OutDataTypeStr', 'fixdt(1,13,6)', 'SampleTime', '0.25', ...
    'PortDimensions', '1');

% ---- despike function (MATLAB Function block) ----
fcnBlk = [mdl '/DespikeRound'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnBlk, ...
    'Position', [130 45 260 90]);
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnBlk);
chart.Script = [ ...
'function draft = despike(echo)', newline, ...
'%#codegen', newline, ...
'persistent hist', newline, ...
'if isempty(hist)', newline, ...
'    hist = zeros(3,1);', newline, ...
'end', newline, ...
'x = double(echo);', newline, ...
'w = [x; hist];', newline, ...
's = sort(w);', newline, ...
'mid2 = s(2) + s(3);', newline, ...
'draft = fi(floor(mid2*32 + 0.5)/64, 1, 13, 6);', newline, ...
'hist = [x; hist(1:2)];', newline, ...
'end', newline];

dIn = chart.find('-isa', 'Stateflow.Data', 'Name', 'echo');
dIn.Scope = 'Input';
dIn.DataType = 'fixdt(1,13,6)';
dOut = chart.find('-isa', 'Stateflow.Data', 'Name', 'draft');
dOut.Scope = 'Output';
dOut.DataType = 'fixdt(1,13,6)';

% ---- root outport: draft ----
outBlk = [mdl '/draft'];
add_block('simulink/Sinks/Out1', outBlk, 'Position', [330 60 360 74]);
set_param(outBlk, 'OutDataTypeStr', 'fixdt(1,13,6)', 'SampleTime', '0.25');

% ---- wiring ----
add_line(mdl, 'echo/1', 'DespikeRound/1', 'autorouting', 'on');
add_line(mdl, 'DespikeRound/1', 'draft/1', 'autorouting', 'on');

set_param(mdl, 'SimulationCommand', 'update');
end
