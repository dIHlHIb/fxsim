function mdl = build()
%BUILD Builds the focus-correction model and returns its name.
%   Root Inports : Depth fixdt(1,11,3), Heat fixdt(1,11,3)  (0.125 s)
%   Root Outport : Shift fixdt(1,13,5)                       (0.125 s)
%   The surface is a bilinear interpolation of the calibrated grid
%   Depth {0,4,12} mm x Heat {0,8} C, evaluated in exact integer arithmetic
%   with one final round-half-up to the integer Shift word.

mdl = 'focus_correction';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);
set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.125', 'StopTime', '1', 'SaveOutput', 'off', ...
    'ReturnWorkspaceOutputs', 'on');

% ---- root Inports -------------------------------------------------------
inDepth = [mdl '/Depth'];
inHeat  = [mdl '/Heat'];
add_block('simulink/Sources/In1', inDepth, 'Position', [30 40 60 54]);
add_block('simulink/Sources/In1', inHeat,  'Position', [30 120 60 134]);
set_param(inDepth, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,11,3)', ...
    'SampleTime', '0.125', 'PortDimensions', '1');
set_param(inHeat,  'Port', '2', 'OutDataTypeStr', 'fixdt(1,11,3)', ...
    'SampleTime', '0.125', 'PortDimensions', '1');

% ---- surface (MATLAB Function block) ------------------------------------
fcnPath = [mdl '/Shift_Surface'];
add_block('simulink/User-Defined Functions/MATLAB Function', fcnPath, ...
    'Position', [150 60 290 130]);
chart = find(sfroot, '-isa', 'Stateflow.EMChart', 'Path', fcnPath);
chart.Script = surfaceScript();

% replace the default data objects with the three typed interface objects
old = find(chart, '-isa', 'Stateflow.Data');
for i = numel(old):-1:1
    delete(old(i));
end
dDepth = Stateflow.Data(chart);
dDepth.Name = 'Depth';
dDepth.Scope = 'Input';
dDepth.DataType = 'fixdt(1,11,3)';
dDepth.Port = 1;
dHeat = Stateflow.Data(chart);
dHeat.Name = 'Heat';
dHeat.Scope = 'Input';
dHeat.DataType = 'fixdt(1,11,3)';
dHeat.Port = 2;
dOut = Stateflow.Data(chart);
dOut.Name = 'Shift';
dOut.Scope = 'Output';
dOut.DataType = 'fixdt(1,13,5)';
dOut.Port = 1;

% ---- root Outport ---------------------------------------------------------
outShift = [mdl '/Shift'];
add_block('simulink/Sinks/Out1', outShift, 'Position', [360 85 390 99]);
set_param(outShift, 'Port', '1', 'OutDataTypeStr', 'fixdt(1,13,5)', ...
    'SampleTime', '0.125', 'PortDimensions', '1');

% ---- wiring ----------------------------------------------------------------
add_line(mdl, 'Depth/1', 'Shift_Surface/1', 'autorouting', 'on');
add_line(mdl, 'Heat/1', 'Shift_Surface/2', 'autorouting', 'on');
add_line(mdl, 'Shift_Surface/1', 'Shift/1', 'autorouting', 'on');

end

function s = surfaceScript()
L = {
'function Shift = surface(Depth, Heat)'
'% Clip physical inputs, then convert to exact integer words:'
'%   Depth words of 1/8 mm (0..96), Heat words of 1/8 C (0..64).'
'd = min(max(double(Depth), 0), 12);'
'h = min(max(double(Heat), 0), 8);'
'Dw = int32(round(d * 8));'
'Hw = int32(round(h * 8));'
'% Calibrated grid words (Shift stored words).'
'% Heat 0 : Depth 0 -> -192, 4 -> 147, 12 -> 381'
'% Heat 8 : Depth 0 -> 119,  4 -> -41, 12 -> 210'
'if Dw <= 32'
'    % cell Depth [0,4] mm; fraction s = Dw/32'
'    den = int32(32);'
'    sn  = Dw;'
'    A = int32(-192); B = int32(147);  % Heat 0 at Depth 0, 4'
'    C = int32(119);  E = int32(-41);  % Heat 8 at Depth 0, 4'
'else'
'    % cell Depth [4,12] mm; fraction s = (Dw-32)/64'
'    den = int32(64);'
'    sn  = Dw - int32(32);'
'    A = int32(147);  B = int32(381);  % Heat 0 at Depth 4, 12'
'    C = int32(-41);  E = int32(210);  % Heat 8 at Depth 4, 12'
'end'
'% Heat fraction t = Hw/64 over the [0,8] C cell.'
'% Exact weighted sum W over a common denominator 64*den.'
'W = (int32(64) - Hw) * ((den - sn) * A + sn * B) + Hw * ((den - sn) * C + sn * E);'
'M = int32(64) * den;'
'% Round to nearest integer, exact half toward +inf: floor((2W+M)/(2M)).'
'k = idivide(int32(2) * W + M, int32(2) * M, ''floor'');'
'Shift = fi(double(k) / 32, 1, 13, 5);'
'end'};
s = strjoin(L, newline);
end
