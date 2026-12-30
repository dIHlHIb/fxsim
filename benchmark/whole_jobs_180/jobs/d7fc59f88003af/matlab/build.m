function mdl = build()
% BUILD  Construct and load the inclined cargo platform correction model.
%   Returns the name of the loaded Simulink model.
%
%   Root ports (all sample time 0.25 s, fixed-step discrete, normal mode):
%     In  1 Cargo   fixdt(1,11,6) scalar
%     In  2 Roll    fixdt(1,11,6) scalar
%     Out 1 Shim    fixdt(1,10,5) scalar
%     Out 2 Outside fixdt(0,3,1)  scalar
%
%   Algorithm (exact on the 1/64 input grid, computed in double which is
%   exact here: all operands are dyadic with < 20 significant bits):
%     cc = clamp(Cargo,0,3), rc = clamp(Roll,-1,1)
%     Outside = 1 if cc~=Cargo or rc~=Roll, else 0
%     Cell 0<=cc<=1 :  v = -1/4 + 2*cc + 5/4*rc - 3/2*cc*rc
%     Cell 1<=cc<=3 :  v = 17/8 - 3/8*cc + rc*(-15/8 + 13/8*cc)
%     Shim = floor(32*v + 1/2)/32   (nearest 1/32, ties toward +inf)

sampleTime = '0.25';
mdl = 'CargoShimCorrection';

if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
stale = sfroot().find('-isa', 'Stateflow.Machine', 'Name', mdl);
for k = 1:numel(stale)
    delete(stale(k));
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', sampleTime);

% ---- root Inports -------------------------------------------------------
inCargo = [mdl '/Cargo'];
inRoll  = [mdl '/Roll'];
add_block('simulink/Sources/In1', inCargo, 'Position', [30 60 60 74]);
add_block('simulink/Sources/In1', inRoll,  'Position', [30 120 60 134]);
set_param(inCargo, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,11,6)', ...
    'SampleTime', sampleTime, 'PortDimensions', '1');
set_param(inRoll,  'Port', '2', 'OutDataTypeStr', 'fixdt(1,11,6)', ...
    'SampleTime', sampleTime, 'PortDimensions', '1');

% ---- correction core (MATLAB Function block, no delays) ------------------
fcnPath = [mdl '/Correction'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnPath, ...
    'Position', [150 60 290 150]);

rt = sfroot;
mach = rt.find('-isa', 'Stateflow.Machine', 'Name', mdl);
chart = mach.find('-isa', 'Stateflow.EMChart', 'Path', fcnPath);
if isempty(chart)
    error('build:chart', 'MATLAB Function chart not found');
end
chart.Script = strjoin({ ...
 'function [Shim, Outside] = correct(Cargo, Roll)', ...
 'c = double(Cargo);', ...
 'r = double(Roll);', ...
 'cc = min(max(c, 0), 3);', ...
 'rc = min(max(r, -1), 1);', ...
 'if cc ~= c || rc ~= r', ...
 '    flag = 1;', ...
 'else', ...
 '    flag = 0;', ...
 'end', ...
 'if cc <= 1', ...
 '    v = -0.25 + 2*cc + 1.25*rc - 1.5*cc*rc;', ...
 'else', ...
 '    v = 2.125 - 0.375*cc + rc*(-1.875 + 1.625*cc);', ...
 'end', ...
 'Shim = fi(floor(32*v + 0.5)/32, 1, 10, 5);', ...
 'Outside = fi(flag, 0, 3, 1);', ...
 'end'}, newline);

% Interface data: the script signature defines them; set scope and type.
setInterface(chart, {'Cargo','Roll'}, {'Shim','Outside'}, ...
    {'fixdt(1,11,6)','fixdt(1,11,6)'}, {'fixdt(1,10,5)','fixdt(0,3,1)'});

% ---- root Outports ------------------------------------------------------
outShim = [mdl '/Shim'];
outOut  = [mdl '/Outside'];
add_block('simulink/Sinks/Out1', outShim, 'Position', [360 70 390 84]);
add_block('simulink/Sinks/Out1', outOut,  'Position', [360 130 390 144]);
set_param(outShim, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,10,5)', ...
    'SampleTime', sampleTime, 'PortDimensions', '1');
set_param(outOut,  'Port', '2', 'OutDataTypeStr', 'fixdt(0,3,1)', ...
    'SampleTime', sampleTime, 'PortDimensions', '1');

% ---- wiring -------------------------------------------------------------
add_line(mdl, 'Cargo/1', 'Correction/1');
add_line(mdl, 'Roll/1',  'Correction/2');
add_line(mdl, 'Correction/1', 'Shim/1');
add_line(mdl, 'Correction/2', 'Outside/1');

set_param(mdl, 'SimulationCommand', 'update');
end

function setInterface(chart, inNames, outNames, inTypes, outTypes)
% Set scope and fixed-point type of the chart's interface data by name.
ds = chart.find('-isa', 'Stateflow.Data');
for k = 1:numel(ds)
    nm = ds(k).Name;
    idx = find(strcmp(nm, inNames), 1);
    jdx = find(strcmp(nm, outNames), 1);
    if ~isempty(idx)
        ds(k).Scope = 'Input';
        ds(k).DataType = inTypes{idx};
        ds(k).Props.Array.Size = '1';
    elseif ~isempty(jdx)
        ds(k).Scope = 'Output';
        ds(k).DataType = outTypes{jdx};
        ds(k).Props.Array.Size = '1';
    else
        error('build:data', 'unexpected chart data %s', nm);
    end
end
end
