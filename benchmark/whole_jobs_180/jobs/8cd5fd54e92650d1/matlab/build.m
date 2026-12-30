function mdl = build()
%BUILD Create the dust-monitor spark rejection model headlessly.
%   Returns the name of the loaded Simulink model.
%
%   Root ports:
%     In  scatter  fixdt(1,13,3) scalar, 0.25 s   (mV)
%     Out trend    fixdt(1,13,3) scalar, 0.25 s   (mV)  running median of 3
%     Out impulse  fixdt(1,10,3) scalar, 0.25 s   (mV)  saturated (x - trend)
%
%   trend(k)   = median(x(k), x(k-1), x(k-2)), with x(-1)=x(-2)=3.25 mV
%   impulse(k) = clip(x(k) - trend(k)) to the range of fixdt(1,10,3)

mdl = 'dust_spark_reject';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', '0.25', 'StopTime', '10', 'SaveOutput', 'off', ...
    'ReturnWorkspaceOutputs', 'off');

T  = 0.25;
tXX = 'fixdt(1,13,3)';
tImp = 'fixdt(1,10,3)';
tAcc = 'fixdt(1,14,3)';   % exact sum of two 13-bit words (range +-8191 words)

% Root inport
add_block('simulink/Sources/In1', [mdl '/scatter'], 'Position', [30 60 60 74]);
set_param([mdl '/scatter'], 'OutDataTypeStr', tXX, 'SampleTime', num2str(T), ...
    'PortDimensions', '1');

% Two-sample history (x(k-1), x(k-2)), initial value 3.25 mV
add_block('simulink/Discrete/Unit Delay', [mdl '/z1'], 'Position', [120 100 150 130]);
set_param([mdl '/z1'], 'InitialCondition', '3.25', ...
    'SampleTime', num2str(T));
add_block('simulink/Discrete/Unit Delay', [mdl '/z2'], 'Position', [210 100 240 130]);
set_param([mdl '/z2'], 'InitialCondition', '3.25', ...
    'SampleTime', num2str(T));

% Median of three: max( min(a,b), min( max(a,b), c ) )
add_block('simulink/Math Operations/MinMax', [mdl '/minAB'], 'Position', [300 40 340 70]);
set_param([mdl '/minAB'], 'Function', 'min', 'Inputs', '2', 'OutDataTypeStr', tXX);
add_block('simulink/Math Operations/MinMax', [mdl '/maxAB'], 'Position', [300 110 340 140]);
set_param([mdl '/maxAB'], 'Function', 'max', 'Inputs', '2', 'OutDataTypeStr', tXX);
add_block('simulink/Math Operations/MinMax', [mdl '/minMC'], 'Position', [380 110 420 140]);
set_param([mdl '/minMC'], 'Function', 'min', 'Inputs', '2', 'OutDataTypeStr', tXX);
add_block('simulink/Math Operations/MinMax', [mdl '/maxOut'], 'Position', [460 60 500 90]);
set_param([mdl '/maxOut'], 'Function', 'max', 'Inputs', '2', 'OutDataTypeStr', tXX);

% Root outport trend
add_block('simulink/Sinks/Out1', [mdl '/trend'], 'Position', [560 65 590 79]);
set_param([mdl '/trend'], 'OutDataTypeStr', tXX, 'SampleTime', num2str(T), ...
    'PortDimensions', '1');

% Diagnostic: exact difference, then saturate to fixdt(1,10,3)
add_block('simulink/Math Operations/Sum', [mdl '/diff'], 'Position', [560 150 590 180]);
set_param([mdl '/diff'], 'Inputs', '+-', 'OutDataTypeStr', tAcc, ...
    'SaturateOnIntegerOverflow', 'off');
add_block('simulink/Discontinuities/Saturation', [mdl '/sat'], ...
    'Position', [630 150 670 180]);
set_param([mdl '/sat'], 'UpperLimit', '63.875', 'LowerLimit', '-64', ...
    'OutDataTypeStr', tImp);

add_block('simulink/Sinks/Out1', [mdl '/impulse'], 'Position', [720 155 750 169]);
set_param([mdl '/impulse'], 'OutDataTypeStr', tImp, 'SampleTime', num2str(T), ...
    'PortDimensions', '1');

% Wiring
add_line(mdl, 'scatter/1', 'z1/1');
add_line(mdl, 'z1/1', 'z2/1');
add_line(mdl, 'scatter/1', 'minAB/1');
add_line(mdl, 'z1/1', 'minAB/2');
add_line(mdl, 'scatter/1', 'maxAB/1');
add_line(mdl, 'z1/1', 'maxAB/2');
add_line(mdl, 'maxAB/1', 'minMC/1');
add_line(mdl, 'z2/1', 'minMC/2');
add_line(mdl, 'minAB/1', 'maxOut/1');
add_line(mdl, 'minMC/1', 'maxOut/2');
add_line(mdl, 'maxOut/1', 'trend/1');
add_line(mdl, 'scatter/1', 'diff/1');
add_line(mdl, 'maxOut/1', 'diff/2');
add_line(mdl, 'diff/1', 'sat/1');
add_line(mdl, 'sat/1', 'impulse/1');

