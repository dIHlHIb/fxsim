function mdl = build()
%BUILD Spool brake calibration: memoryless map of the signed speed word.
%   Root In1  'speed' : fixdt(1,11,4), scalar, period 0.0625 s
%   Root Out1 'brake' : fixdt(1,9,6),  scalar, period 0.0625 s
%   brake = -sign(speed) * I(|speed|), I from the calibration table, 0 at zero.

mdl = 'spool_brake_calibration';
Ts  = '0.0625';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts, 'StopTime', '1');

% ---- root input ----
inB = [mdl '/speed'];
add_block('simulink/Sources/In1', inB, 'Position', [30 60 60 74]);
set_param(inB, 'OutDataTypeStr', 'fixdt(1,11,4)', 'SampleTime', Ts, ...
    'PortDimensions', '1', 'Interpolate', 'off');

% ---- calibration logic (MATLAB Function block) ----
fcnB = [mdl '/brake_map'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnB, ...
    'Position', [120 45 260 90]);
rt  = sfroot;
ch  = rt.find('-isa', 'Stateflow.EMChart', 'Path', fcnB);
ch.Script = strjoin({
 'function y = brake_map(u)'
 '% u: speed stored as fixdt(1,11,4); w = stored integer word'
 'w = int32(round(double(u) * 16));'
 'm = abs(w);'
 'if m >= 176'
 '    c = 74;'
 'elseif m >= 110'
 '    c = 69;'
 'elseif m >= 75'
 '    c = 44;'
 'elseif m >= 40'
 '    c = 48;'
 'elseif m >= 21'
 '    c = 29;'
 'elseif m >= 6'
 '    c = 11;'
 'else'
 '    c = 0;'
 'end'
 'if w > 0'
 '    s = -1;'
 'elseif w < 0'
 '    s = 1;'
 'else'
 '    s = 0;'
 'end'
 '% stored output word is s*c; real value = word * 2^-6'
 'y = fi(double(s * c) / 64, 1, 9, 6);'
 'end'}, newline);
dd = ch.find('-isa', 'Stateflow.Data');
for k = 1:numel(dd)
    if strcmp(dd(k).Scope, 'Input')
        dd(k).Name = 'u';  dd(k).DataType = 'fixdt(1,11,4)';
    elseif strcmp(dd(k).Scope, 'Output')
        dd(k).Name = 'y';  dd(k).DataType = 'fixdt(1,9,6)';
    end
end

% ---- root output ----
outB = [mdl '/brake'];
add_block('simulink/Sinks/Out1', outB, 'Position', [330 60 360 74]);
set_param(outB, 'OutDataTypeStr', 'fixdt(1,9,6)', 'SampleTime', Ts, ...
    'PortDimensions', '1');

add_line(mdl, 'speed/1', 'brake_map/1', 'autorouting', 'on');
add_line(mdl, 'brake_map/1', 'brake/1', 'autorouting', 'on');
end
