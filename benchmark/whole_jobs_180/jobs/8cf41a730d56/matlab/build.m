function mdl = build()
%BUILD Construct the indexing-carousel model in memory and return its name.
%   Root Inports : mass (fixdt(0,12,5)), step (fixdt(0,2,0)), purge (fixdt(0,2,0))
%   Root Outports: inspect (fixdt(0,12,5)), release (fixdt(0,12,5)), retained (fixdt(0,14,5))
%   All ports sample at 0.125 s. Nothing is saved to disk.
%
%   The carousel state machine is a MATLAB Function block that works on
%   doubles. Every value it produces is a multiple of 2^-5 below 200 g, so
%   the double arithmetic is exact. Data Type Conversion blocks then cast
%   each output to its fixed-point type without any rounding or saturation.

mdl = 'carousel_design';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
load_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StopTime', '10');

% ---- root inports -------------------------------------------------------
inNames = {'mass', 'step', 'purge'};
inTypes = {'fixdt(0,12,5)', 'fixdt(0,2,0)', 'fixdt(0,2,0)'};
for k = 1:3
    b = [mdl '/' inNames{k}];
    add_block('simulink/Sources/In1', b, 'Position', [30, 40 + 70*(k-1), 60, 54 + 70*(k-1)]);
    set_param(b, 'Port', num2str(k), 'OutDataTypeStr', inTypes{k}, ...
        'SampleTime', '0.125');
end

% ---- MATLAB Function block (state machine) -----------------------------
fb = [mdl '/carousel'];
add_block('simulink/User-Defined Functions/MATLAB Function', fb, ...
    'Position', [150, 40, 330, 230]);
rt = sfroot;
chart = rt.find('-isa', 'Stateflow.EMChart', 'Path', fb);
chart.Script = [ ...
'function [inspect, release, retained] = carousel(mass, step, purge)' newline ...
'% Five-position carousel. pos(1) is the newest position, pos(5) the oldest.' newline ...
'persistent pos' newline ...
'if isempty(pos)' newline ...
'    pos = zeros(1, 5);' newline ...
'end' newline ...
'release = 0;' newline ...
'if purge == 1' newline ...
'    pos = zeros(1, 5);' newline ...
'elseif step == 1' newline ...
'    release = pos(5);' newline ...
'    pos = [double(mass), pos(1:4)];' newline ...
'end' newline ...
'inspect = pos(3);' newline ...
'retained = sum(pos);' newline ...
'end' newline];
% Outputs stay double inside the chart; input types are declared so the
% block sees the same fixed-point inputs as the root ports.
dat = chart.find('-isa', 'Stateflow.Data');
inTy = struct('mass', 'fixdt(0,12,5)', 'step', 'fixdt(0,2,0)', 'purge', 'fixdt(0,2,0)');
for i = 1:numel(dat)
    if strcmp(dat(i).Scope, 'Input') && isfield(inTy, dat(i).Name)
        dat(i).DataType = inTy.(dat(i).Name);
    end
end

% ---- output casts and root outports ------------------------------------
outNames = {'inspect', 'release', 'retained'};
outTypes = {'fixdt(0,12,5)', 'fixdt(0,12,5)', 'fixdt(0,14,5)'};
for k = 1:3
    cb = [mdl '/cast_' outNames{k}];
    add_block('simulink/Signal Attributes/Data Type Conversion', cb, ...
        'Position', [360, 60 + 80*(k-1), 400, 90 + 80*(k-1)]);
    set_param(cb, 'OutDataTypeStr', outTypes{k}, 'RndMeth', 'Nearest', ...
        'SaturateOnIntegerOverflow', 'on');
    b = [mdl '/' outNames{k}];
    add_block('simulink/Sinks/Out1', b, 'Position', [440, 60 + 80*(k-1), 470, 74 + 80*(k-1)]);
    set_param(b, 'Port', num2str(k), 'SampleTime', '0.125');
end

% ---- wiring -------------------------------------------------------------
for k = 1:3
    add_line(mdl, [inNames{k} '/1'], sprintf('carousel/%d', k), 'autorouting', 'on');
end
for k = 1:3
    add_line(mdl, sprintf('carousel/%d', k), ['cast_' outNames{k} '/1'], 'autorouting', 'on');
    add_line(mdl, ['cast_' outNames{k} '/1'], [outNames{k} '/1'], 'autorouting', 'on');
end
end
