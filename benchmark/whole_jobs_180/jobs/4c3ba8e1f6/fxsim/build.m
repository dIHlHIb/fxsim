function modelName = build()
%BUILD  Dual wavelength envelope monitor (discrete, Ts = 0.00390625 s).
%   Creates the model in memory and returns its name. No stimulus is included.
%
%   Photo    fixdt(1,12,7)  [amber blue], dimension 2, root Inport 1
%   Envelope fixdt(0,10,6)  [amber blue], dimension 2, root Outport 1
%   Contrast fixdt(1,11,6)  scalar, root Outport 2
%
%   Every arithmetic stage is exact: the word lengths and fraction lengths
%   below hold each intermediate value without rounding, and the only
%   rounding is the final conversion to 1/64 V with ties to even.

modelName = 'envelope_monitor';
Ts = '0.00390625';

% Types
tPhoto = 'fixdt(1,12,7)';
tS     = 'fixdt(1,20,7)';    % 9a-b, 5b-a in 1/128 V
tW     = 'fixdt(1,20,10)';   % corrected and clamped readings, 10 fraction bits
tBig   = 'fixdt(1,20,13)';   % unquantised envelope, 13 fraction bits
tEnv   = 'fixdt(0,10,6)';    % envelope, 1/64 V
tCon   = 'fixdt(1,11,6)';    % contrast
tK     = 'fixdt(1,16,15)';   % power-of-two gains 1/8, 1/4, 3/8 (exact)
tInt   = 'fixdt(1,16,0)';    % integer gains 9, 5, -1

if bdIsLoaded(modelName)
    close_system(modelName, 0);
end
new_system(modelName);

set_param(modelName, 'SolverType', 'Fixed-step');
set_param(modelName, 'Solver', 'FixedStepDiscrete');
set_param(modelName, 'FixedStep', Ts);

% Root ports
add_block('simulink/Sources/In1', [modelName '/Photo'], ...
    'Port', '1', 'PortDimensions', '2', 'SampleTime', Ts, 'OutDataTypeStr', tPhoto);
add_block('simulink/Sinks/Out1', [modelName '/Envelope'], 'Port', '1');
add_block('simulink/Sinks/Out1', [modelName '/Contrast'], 'Port', '2');

% Split the reading into amber (a = Photo(1)) and blue (b = Photo(2))
add_block('simulink/Signal Routing/Demux', [modelName '/SplitPhoto'], 'Outputs', '2');
add_line(modelName, 'Photo/1', 'SplitPhoto/1');

% Amber: (9a - b) / 8
addGain('GainNineA', '9', tInt, tS);
addSum('SumAmber', '+-', tS, tS);
addGain('GainEighth', '0.125', tK, tW);
addSat('ClampAmber', tW);
% Blue: (5b - a) / 4
addGain('GainFiveB', '5', tInt, tS);
addSum('SumBlue', '+-', tS, tS);
addGain('GainQuarter', '0.25', tK, tW);
addSat('ClampBlue', tW);

add_line(modelName, 'SplitPhoto/1', 'GainNineA/1');
add_line(modelName, 'GainNineA/1', 'SumAmber/1');
add_line(modelName, 'SplitPhoto/2', 'SumAmber/2');
add_line(modelName, 'SumAmber/1', 'GainEighth/1');
add_line(modelName, 'GainEighth/1', 'ClampAmber/1');

add_line(modelName, 'SplitPhoto/2', 'GainFiveB/1');
add_line(modelName, 'GainFiveB/1', 'SumBlue/1');
add_line(modelName, 'SplitPhoto/1', 'SumBlue/2');
add_line(modelName, 'SumBlue/1', 'GainQuarter/1');
add_line(modelName, 'GainQuarter/1', 'ClampBlue/1');

% Both readings as one vector, amber first
add_block('simulink/Signal Routing/Mux', [modelName '/Readings'], 'Inputs', '2');
add_line(modelName, 'ClampAmber/1', 'Readings/1');
add_line(modelName, 'ClampBlue/1', 'Readings/2');

% Envelope loop on the 2-element vector: lane 1 amber, lane 2 blue
add_block('simulink/Discrete/Unit Delay', [modelName '/PrevEnvelope'], 'InitialCondition', '0');
add_block('simulink/Math Operations/Sum', [modelName '/Difference'], 'Inputs', '+-', ...
    'AccumDataTypeStr', tW, 'OutDataTypeStr', tW);
add_block('simulink/Discontinuities/Saturation', [modelName '/PositivePart'], ...
    'UpperLimit', '12', 'LowerLimit', '0', 'OutDataTypeStr', tW);
add_block('simulink/Math Operations/Gain', [modelName '/OneEighth'], 'Gain', '0.125', ...
    'ParamDataTypeStr', tK, 'OutDataTypeStr', tBig, 'RndMeth', 'Floor');
add_block('simulink/Math Operations/Gain', [modelName '/ThreeEighths'], 'Gain', '0.375', ...
    'ParamDataTypeStr', tK, 'OutDataTypeStr', tBig, 'RndMeth', 'Floor');
add_block('simulink/Math Operations/Sum', [modelName '/Unrounded'], 'Inputs', '+++', ...
    'AccumDataTypeStr', tBig, 'OutDataTypeStr', tBig);
add_block('simulink/Signal Attributes/Data Type Conversion', [modelName '/Quantise'], ...
    'OutDataTypeStr', tEnv, 'RndMeth', 'Convergent', 'SaturateOnIntegerOverflow', 'on');

% new = prev + (r - prev)/8 + (3/8) * max(r - prev, 0)
%     = prev + (r - prev)/2 on a rise or equality, prev + (r - prev)/8 on a fall
add_line(modelName, 'Readings/1', 'Difference/1');
add_line(modelName, 'PrevEnvelope/1', 'Difference/2');
add_line(modelName, 'Difference/1', 'PositivePart/1');
add_line(modelName, 'Difference/1', 'OneEighth/1');
add_line(modelName, 'PositivePart/1', 'ThreeEighths/1');
add_line(modelName, 'PrevEnvelope/1', 'Unrounded/1');
add_line(modelName, 'OneEighth/1', 'Unrounded/2');
add_line(modelName, 'ThreeEighths/1', 'Unrounded/3');
add_line(modelName, 'Unrounded/1', 'Quantise/1');
add_line(modelName, 'Quantise/1', 'PrevEnvelope/1');

% Outputs
add_line(modelName, 'Quantise/1', 'Envelope/1');

% Contrast = amber - blue
add_block('simulink/Signal Routing/Demux', [modelName '/SplitEnvelope'], 'Outputs', '2');
add_line(modelName, 'Quantise/1', 'SplitEnvelope/1');
add_block('simulink/Math Operations/Sum', [modelName '/ContrastSum'], 'Inputs', '+-', ...
    'AccumDataTypeStr', tCon, 'OutDataTypeStr', tCon);
add_line(modelName, 'SplitEnvelope/1', 'ContrastSum/1');
add_line(modelName, 'SplitEnvelope/2', 'ContrastSum/2');
add_line(modelName, 'ContrastSum/1', 'Contrast/1');

% (the Readings Mux and the loop are on the same sample time, inherited from Photo)
    function addGain(name, value, paramType, outType)
        add_block('simulink/Math Operations/Gain', [modelName '/' name], 'Gain', value, ...
            'ParamDataTypeStr', paramType, 'OutDataTypeStr', outType, 'RndMeth', 'Floor');
    end
    function addSum(name, signs, accType, outType)
        add_block('simulink/Math Operations/Sum', [modelName '/' name], 'Inputs', signs, ...
            'AccumDataTypeStr', accType, 'OutDataTypeStr', outType);
    end
    function addSat(name, outType)
        add_block('simulink/Discontinuities/Saturation', [modelName '/' name], ...
            'UpperLimit', '12', 'LowerLimit', '0', 'OutDataTypeStr', outType);
    end
end
