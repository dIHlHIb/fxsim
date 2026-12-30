function name = build()
%BUILD  Dual wavelength envelope monitor (discrete, T = 0.00390625 s).
%   Returns the name of the loaded Simulink model.
%
%   Arithmetic: all internal signals are double (exact for the dyadic
%   values involved).  The only rounding is the envelope quantizer, a Data
%   Type Conversion to fixdt(0,10,6) with 'Convergent' rounding (nearest
%   1/64 V, ties to the even stored word).
%
%   Per tick k, with a = Photo(1)/128, b = Photo(2)/128 and previous
%   quantized envelopes e(k-1):
%     r = clamp([(9a-b)/8; (5b-a)/4], 0, 12)
%     rise (r >= e): n = e + (r-e)/2 ; fall: n = e + (r-e)/8
%     Envelope(k) = quantize(n) ; Contrast(k) = Envelope_amber - Envelope_blue
%   Envelope(k) is stored in a Unit Delay (IC 0) for the next tick.

name = 'dual_wavelength_envelope_monitor';
T = '0.00390625';

if bdIsLoaded(name)
    close_system(name, 0);
end
new_system(name);
load_system(name);

set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', T, 'StartTime', '0');

% ---- root ports -------------------------------------------------------
add_block('simulink/Sources/In1', [name '/Photo'], ...
    'Port', '1', 'PortDimensions', '2', ...
    'OutDataTypeStr', 'fixdt(1,12,7)', 'SampleTime', T, ...
    'Position', [30 80 60 94]);

add_block('simulink/Sinks/Out1', [name '/Envelope'], ...
    'Port', '1', 'OutDataTypeStr', 'fixdt(0,10,6)', ...
    'Position', [1000 60 1030 74]);

add_block('simulink/Sinks/Out1', [name '/Contrast'], ...
    'Port', '2', 'OutDataTypeStr', 'fixdt(1,11,6)', ...
    'Position', [1000 260 1030 274]);

% ---- blocks -----------------------------------------------------------
add_block('simulink/Signal Attributes/Data Type Conversion', [name '/PhotoToDouble'], ...
    'OutDataTypeStr', 'double', 'Position', [100 75 150 100]);

add_block('simulink/Math Operations/Gain', [name '/LeakageCorrect'], ...
    'Multiplication', 'Matrix(K*u)', 'Gain', '[9/8 -1/8; -1/4 5/4]', 'Position', [190 75 250 105]);

add_block('simulink/Discontinuities/Saturation', [name '/Clamp0to12'], ...
    'UpperLimit', '12', 'LowerLimit', '0', 'Position', [290 75 330 105]);

add_block('simulink/Discrete/Unit Delay', [name '/PrevEnvelope'], ...
    'InitialCondition', '0', 'SampleTime', T, 'Position', [290 170 330 200]);

add_block('simulink/Logic and Bit Operations/Relational Operator', [name '/RiseOrEqual'], ...
    'Operator', '>=', 'Position', [390 130 430 160]);

add_block('simulink/Signal Attributes/Data Type Conversion', [name '/BoolToDouble'], ...
    'OutDataTypeStr', 'double', 'Position', [470 130 510 160]);

add_block('simulink/Math Operations/Gain', [name '/Gain3over8'], ...
    'Gain', '3/8', 'Position', [540 130 570 160]);

add_block('simulink/Math Operations/Bias', [name '/Bias1over8'], ...
    'Bias', '1/8', 'Position', [600 130 630 160]);

add_block('simulink/Math Operations/Sum', [name '/Diff'], ...
    'Inputs', '+-', 'Position', [390 210 420 240]);

add_block('simulink/Math Operations/Product', [name '/StepScale'], ...
    'Position', [670 170 700 200]);

add_block('simulink/Math Operations/Sum', [name '/NewRaw'], ...
    'Inputs', '++', 'Position', [740 190 770 220]);

add_block('simulink/Signal Attributes/Data Type Conversion', [name '/QuantEnvelope'], ...
    'OutDataTypeStr', 'fixdt(0,10,6)', 'RndMeth', 'Convergent', ...
    'SaturateOnIntegerOverflow', 'on', 'Position', [810 180 870 210]);

add_block('simulink/Signal Attributes/Data Type Conversion', [name '/EnvToDouble'], ...
    'OutDataTypeStr', 'double', 'Position', [910 180 960 210]);

add_block('simulink/Math Operations/Gain', [name '/AmberMinusBlue'], ...
    'Multiplication', 'Matrix(K*u)', 'Gain', '[1 -1]', 'Position', [910 260 960 290]);

add_block('simulink/Signal Attributes/Data Type Conversion', [name '/QuantContrast'], ...
    'OutDataTypeStr', 'fixdt(1,11,6)', 'RndMeth', 'Convergent', ...
    'SaturateOnIntegerOverflow', 'on', 'Position', [910 320 960 350]);

% ---- wiring -----------------------------------------------------------
add_line(name, 'Photo/1', 'PhotoToDouble/1', 'autorouting', 'on');
add_line(name, 'PhotoToDouble/1', 'LeakageCorrect/1', 'autorouting', 'on');
add_line(name, 'LeakageCorrect/1', 'Clamp0to12/1', 'autorouting', 'on');

add_line(name, 'Clamp0to12/1', 'RiseOrEqual/1', 'autorouting', 'on');
add_line(name, 'Clamp0to12/1', 'Diff/1', 'autorouting', 'on');
add_line(name, 'PrevEnvelope/1', 'RiseOrEqual/2', 'autorouting', 'on');
add_line(name, 'PrevEnvelope/1', 'Diff/2', 'autorouting', 'on');
add_line(name, 'PrevEnvelope/1', 'NewRaw/1', 'autorouting', 'on');

add_line(name, 'RiseOrEqual/1', 'BoolToDouble/1', 'autorouting', 'on');
add_line(name, 'BoolToDouble/1', 'Gain3over8/1', 'autorouting', 'on');
add_line(name, 'Gain3over8/1', 'Bias1over8/1', 'autorouting', 'on');
add_line(name, 'Bias1over8/1', 'StepScale/1', 'autorouting', 'on');
add_line(name, 'Diff/1', 'StepScale/2', 'autorouting', 'on');
add_line(name, 'StepScale/1', 'NewRaw/2', 'autorouting', 'on');

add_line(name, 'NewRaw/1', 'QuantEnvelope/1', 'autorouting', 'on');
add_line(name, 'QuantEnvelope/1', 'Envelope/1', 'autorouting', 'on');
add_line(name, 'QuantEnvelope/1', 'EnvToDouble/1', 'autorouting', 'on');
add_line(name, 'EnvToDouble/1', 'PrevEnvelope/1', 'autorouting', 'on');

add_line(name, 'EnvToDouble/1', 'AmberMinusBlue/1', 'autorouting', 'on');
add_line(name, 'AmberMinusBlue/1', 'QuantContrast/1', 'autorouting', 'on');
add_line(name, 'QuantContrast/1', 'Contrast/1', 'autorouting', 'on');

end
