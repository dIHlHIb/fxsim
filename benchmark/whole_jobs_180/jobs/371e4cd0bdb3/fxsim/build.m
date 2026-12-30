function modelName = build()
% BUILD  Scanner calibration: angle (fixdt(1,12,7)) -> shift (fixdt(1,9,6)),
%        exposure (fixdt(0,8,4)). Discrete, period 0.0625 s, zero latency.
%
%   Each output is an exact piecewise-linear interpolation of the calibration
%   table (1-D Lookup Table, Linear point-slope, Clip extrapolation) carried in
%   a wide intermediate type fixdt(.,32,24), followed by a Data Type Conversion
%   with Nearest rounding and saturation to the compiled output type.
%   Only Simulink and Fixed-Point Designer blocks are used; no stimulus.

modelName = 'scanner_calibration';
Ts = '0.0625';

if bdIsLoaded(modelName)
    close_system(modelName, 0);
end
new_system(modelName);

% ---- model configuration: discrete, fixed step equal to the sample period
set_param(modelName, 'SolverType', 'Fixed-step');
set_param(modelName, 'Solver', 'FixedStepDiscrete');
set_param(modelName, 'FixedStep', Ts);

% ---- root Inport: angle
pIn = [modelName '/angle'];
add_block('simulink/Sources/In1', pIn, 'Position', [30 80 60 94]);
set_param(pIn, 'Port', '1');
set_param(pIn, 'OutDataTypeStr', 'fixdt(1,12,7)');
set_param(pIn, 'PortDimensions', '1');
set_param(pIn, 'SampleTime', Ts);

% ---- shift path
bLS = [modelName '/LUT_shift'];
add_block('simulink/Lookup Tables/1-D Lookup Table', bLS, 'Position', [120 40 200 80]);
set_param(bLS, 'NumberOfTableDimensions', '1');
set_param(bLS, 'BreakpointsSpecification', 'Explicit values');
set_param(bLS, 'BreakpointsForDimension1', '[-3 -1 0 4 6]');
set_param(bLS, 'BreakpointsForDimension1DataTypeStr', 'Inherit: Same as corresponding input');
set_param(bLS, 'Table', '[-1.25 0.5 -0.25 2.375 1]');
set_param(bLS, 'TableDataTypeStr', 'Inherit: Same as output');
set_param(bLS, 'InterpMethod', 'Linear point-slope');
set_param(bLS, 'ExtrapMethod', 'Clip');
set_param(bLS, 'OutDataTypeStr', 'fixdt(1,32,24)');
set_param(bLS, 'IntermediateResultsDataTypeStr', 'Inherit: Same as output');
set_param(bLS, 'DiagnosticForOutOfRangeInput', 'None');

bQS = [modelName '/Quantize_shift'];
add_block('simulink/Signal Attributes/Data Type Conversion', bQS, 'Position', [240 40 290 80]);
set_param(bQS, 'OutDataTypeStr', 'fixdt(1,9,6)');
set_param(bQS, 'RndMeth', 'Nearest');
set_param(bQS, 'SaturateOnIntegerOverflow', 'on');

pShift = [modelName '/shift'];
add_block('simulink/Sinks/Out1', pShift, 'Position', [340 50 370 64]);
set_param(pShift, 'Port', '1');
set_param(pShift, 'SampleTime', Ts);

% ---- exposure path
bLE = [modelName '/LUT_exposure'];
add_block('simulink/Lookup Tables/1-D Lookup Table', bLE, 'Position', [120 120 200 160]);
set_param(bLE, 'NumberOfTableDimensions', '1');
set_param(bLE, 'BreakpointsSpecification', 'Explicit values');
set_param(bLE, 'BreakpointsForDimension1', '[-3 -1 0 4 6]');
set_param(bLE, 'BreakpointsForDimension1DataTypeStr', 'Inherit: Same as corresponding input');
set_param(bLE, 'Table', '[12 5.5 6.25 13 9]');
set_param(bLE, 'TableDataTypeStr', 'Inherit: Same as output');
set_param(bLE, 'InterpMethod', 'Linear point-slope');
set_param(bLE, 'ExtrapMethod', 'Clip');
set_param(bLE, 'OutDataTypeStr', 'fixdt(0,32,24)');
set_param(bLE, 'IntermediateResultsDataTypeStr', 'Inherit: Same as output');
set_param(bLE, 'DiagnosticForOutOfRangeInput', 'None');

bQE = [modelName '/Quantize_exposure'];
add_block('simulink/Signal Attributes/Data Type Conversion', bQE, 'Position', [240 120 290 160]);
set_param(bQE, 'OutDataTypeStr', 'fixdt(0,8,4)');
set_param(bQE, 'RndMeth', 'Nearest');
set_param(bQE, 'SaturateOnIntegerOverflow', 'on');

pExp = [modelName '/exposure'];
add_block('simulink/Sinks/Out1', pExp, 'Position', [340 130 370 144]);
set_param(pExp, 'Port', '2');
set_param(pExp, 'SampleTime', Ts);

% ---- wiring
add_line(modelName, 'angle/1', 'LUT_shift/1', 'autorouting', 'on');
add_line(modelName, 'LUT_shift/1', 'Quantize_shift/1', 'autorouting', 'on');
add_line(modelName, 'Quantize_shift/1', 'shift/1', 'autorouting', 'on');
add_line(modelName, 'angle/1', 'LUT_exposure/1', 'autorouting', 'on');
add_line(modelName, 'LUT_exposure/1', 'Quantize_exposure/1', 'autorouting', 'on');
add_line(modelName, 'Quantize_exposure/1', 'exposure/1', 'autorouting', 'on');

end
