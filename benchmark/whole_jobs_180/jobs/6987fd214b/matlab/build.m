function mdl = build()
%BUILD Build the stripe-signature tally model and return its name.
%   Root Inports : Echo fixdt(0,9,4), Step fixdt(0,3,0)
%   Root Outports: Match fixdt(0,3,0), Total fixdt(0,5,0)
%   All ports and the logic block run at period 0.00390625 s, zero offset.

mdl = 'stripe_tally';
Ts = '0.00390625';

if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StartTime', '0', 'StopTime', 'inf');

% ---- root inports -------------------------------------------------------
inE = [mdl '/Echo'];
inS = [mdl '/Step'];
add_block('simulink/Sources/In1', inE, 'Position', [30 40 60 54]);
add_block('simulink/Sources/In1', inS, 'Position', [30 110 60 124]);
set_param(inE, 'OutDataTypeStr', 'fixdt(0,9,4)', 'SampleTime', Ts, ...
    'PortDimensions', '1', 'Interpolate', 'off');
set_param(inS, 'OutDataTypeStr', 'fixdt(0,3,0)', 'SampleTime', Ts, ...
    'PortDimensions', '1', 'Interpolate', 'off');

% ---- logic --------------------------------------------------------------
fc = [mdl '/Tally'];
add_block('simulink/User-Defined Functions/MATLAB Function', fc, ...
    'Position', [130 40 260 140]);

chart = find(sfroot, '-isa', 'Stateflow.EMChart', 'Path', fc);
chart.Script = tallyScript();

dM = find(chart, '-isa', 'Stateflow.Data', 'Name', 'Match');
dT = find(chart, '-isa', 'Stateflow.Data', 'Name', 'Total');
dM.DataType = 'fixdt(0,3,0)';
dT.DataType = 'fixdt(0,5,0)';

% ---- root outports --------------------------------------------------------
outM = [mdl '/Match'];
outT = [mdl '/Total'];
add_block('simulink/Sinks/Out1', outM, 'Position', [330 50 360 64]);
add_block('simulink/Sinks/Out1', outT, 'Position', [330 110 360 124]);
set_param(outM, 'OutDataTypeStr', 'fixdt(0,3,0)', 'SampleTime', Ts, ...
    'PortDimensions', '1');
set_param(outT, 'OutDataTypeStr', 'fixdt(0,5,0)', 'SampleTime', Ts, ...
    'PortDimensions', '1');

% ---- wiring ---------------------------------------------------------------
add_line(mdl, 'Echo/1', 'Tally/1', 'autorouting', 'on');
add_line(mdl, 'Step/1', 'Tally/2', 'autorouting', 'on');
add_line(mdl, 'Tally/1', 'Match/1', 'autorouting', 'on');
add_line(mdl, 'Tally/2', 'Total/1', 'autorouting', 'on');

end

function s = tallyScript()
L = { ...
'function [Match, Total] = tally(Echo, Step)'
'% Stripe-signature tally. History holds the last four accepted'
'% classifications (oldest first); missing history is dark.'
'persistent hist cnt'
'if isempty(hist)'
'    hist = false(1,4);'
'    cnt = fi(0,0,5,0);'
'end'
'Match = fi(0,0,3,0);'
'if Step == 2'
'    hist = false(1,4);'
'    cnt = fi(0,0,5,0);'
'elseif Step == 1'
'    b = (Echo >= 6.25);'
'    seq = [hist, b];'
'    m = all(seq == [true false true false true]);'
'    hist = seq(2:5);'
'    if m'
'        Match = fi(1,0,3,0);'
'        if cnt < 19'
'            cnt = cast(cnt + 1, ''like'', cnt);'
'        end'
'    end'
'end'
'Total = cnt;'
'end'};
s = strjoin(L, newline);
end
