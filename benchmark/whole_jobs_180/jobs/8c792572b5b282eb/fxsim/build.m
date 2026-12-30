function name = build()
%BUILD Create the flex recorder model without test stimulus and return its name.
%   Root Inport: height (fixdt(1,12,5) x3, 0.0625 s). Root Outports, in order:
%   flex (fixdt(1,16,9) x3), heave (fixdt(1,15,9)), flexBits (fixdt(0,6,0)), heaveBits (fixdt(0,6,0)).
name = 'flex_recorder';
if bdIsLoaded(name), close_system(name, 0); end
new_system(name);
set_param(name, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', 'FixedStep', '0.0625', ...
    'SolverMode', 'SingleTasking', 'ProdHWDeviceType', 'Intel->x86-64 (Windows64)', 'ParameterOverflowMsg', 'error');
blocks = {
    'height', 'simulink/Sources/In1', {'Interpolate', 'off', 'OutDataTypeStr', 'fixdt(1,12,5)', 'PortDimensions', '3', 'SampleTime', '0.0625'};
    'split', 'simulink/Signal Routing/Demux', {'Outputs', '3'};
    'd1L', 'simulink/Discrete/Unit Delay', {'InitialCondition', '0'};
    'd2L', 'simulink/Discrete/Unit Delay', {'InitialCondition', '0'};
    'SL', 'simulink/Math Operations/Sum', {'Inputs', '++++', 'AccumDataTypeStr', 'fixdt(1,18,5)', 'OutDataTypeStr', 'fixdt(1,18,5)'};
    'HL', 'simulink/Math Operations/Gain', {'Gain', '0.25', 'OutDataTypeStr', 'fixdt(1,18,7)', 'ParamDataTypeStr', 'fixdt(1,16,15)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'd1C', 'simulink/Discrete/Unit Delay', {'InitialCondition', '0'};
    'd2C', 'simulink/Discrete/Unit Delay', {'InitialCondition', '0'};
    'SC', 'simulink/Math Operations/Sum', {'Inputs', '++++', 'AccumDataTypeStr', 'fixdt(1,18,5)', 'OutDataTypeStr', 'fixdt(1,18,5)'};
    'HC', 'simulink/Math Operations/Gain', {'Gain', '0.25', 'OutDataTypeStr', 'fixdt(1,18,7)', 'ParamDataTypeStr', 'fixdt(1,16,15)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'd1R', 'simulink/Discrete/Unit Delay', {'InitialCondition', '0'};
    'd2R', 'simulink/Discrete/Unit Delay', {'InitialCondition', '0'};
    'SR', 'simulink/Math Operations/Sum', {'Inputs', '++++', 'AccumDataTypeStr', 'fixdt(1,18,5)', 'OutDataTypeStr', 'fixdt(1,18,5)'};
    'HR', 'simulink/Math Operations/Gain', {'Gain', '0.25', 'OutDataTypeStr', 'fixdt(1,18,7)', 'ParamDataTypeStr', 'fixdt(1,16,15)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'T', 'simulink/Math Operations/Sum', {'Inputs', '++++', 'AccumDataTypeStr', 'fixdt(1,20,7)', 'OutDataTypeStr', 'fixdt(1,20,7)'};
    'heaveIdeal', 'simulink/Math Operations/Gain', {'Gain', '0.25', 'OutDataTypeStr', 'fixdt(1,20,9)', 'ParamDataTypeStr', 'fixdt(1,16,15)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'fxL', 'simulink/Math Operations/Sum', {'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,20,9)', 'OutDataTypeStr', 'fixdt(1,20,9)'};
    'fxC', 'simulink/Math Operations/Sum', {'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,20,9)', 'OutDataTypeStr', 'fixdt(1,20,9)'};
    'fxR', 'simulink/Math Operations/Sum', {'Inputs', '+-', 'AccumDataTypeStr', 'fixdt(1,20,9)', 'OutDataTypeStr', 'fixdt(1,20,9)'};
    'flexQL', 'simulink/Signal Attributes/Data Type Conversion', {'OutDataTypeStr', 'fixdt(1,10,4)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'flexRL', 'simulink/Signal Attributes/Data Type Conversion', {'OutDataTypeStr', 'fixdt(1,16,9)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'flexQC', 'simulink/Signal Attributes/Data Type Conversion', {'OutDataTypeStr', 'fixdt(1,10,4)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'flexRC', 'simulink/Signal Attributes/Data Type Conversion', {'OutDataTypeStr', 'fixdt(1,16,9)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'flexQR', 'simulink/Signal Attributes/Data Type Conversion', {'OutDataTypeStr', 'fixdt(1,10,4)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'flexRR', 'simulink/Signal Attributes/Data Type Conversion', {'OutDataTypeStr', 'fixdt(1,16,9)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'heaveQ', 'simulink/Signal Attributes/Data Type Conversion', {'OutDataTypeStr', 'fixdt(1,7,2)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'heaveR', 'simulink/Signal Attributes/Data Type Conversion', {'OutDataTypeStr', 'fixdt(1,15,9)', 'RndMeth', 'Nearest', 'SaturateOnIntegerOverflow', 'on'};
    'flexVec', 'simulink/Signal Routing/Mux', {'Inputs', '3'};
    'bitsFlexC', 'simulink/Sources/Constant', {'OutDataTypeStr', 'fixdt(0,6,0)', 'Value', '10'};
    'bitsHeaveC', 'simulink/Sources/Constant', {'OutDataTypeStr', 'fixdt(0,6,0)', 'Value', '7'};
    'flex', 'simulink/Sinks/Out1', {};
    'heave', 'simulink/Sinks/Out1', {};
    'flexBits', 'simulink/Sinks/Out1', {};
    'heaveBits', 'simulink/Sinks/Out1', {};
};
for j = 1:size(blocks, 1)
    add_block(blocks{j, 2}, [name '/' blocks{j, 1}], blocks{j, 3}{:});
end
wires = {
    'height', 1, 'split', 1;
    'split', 1, 'd1L', 1;
    'd1L', 1, 'd2L', 1;
    'split', 1, 'SL', 1;
    'd1L', 1, 'SL', 2;
    'd1L', 1, 'SL', 3;
    'd2L', 1, 'SL', 4;
    'SL', 1, 'HL', 1;
    'split', 2, 'd1C', 1;
    'd1C', 1, 'd2C', 1;
    'split', 2, 'SC', 1;
    'd1C', 1, 'SC', 2;
    'd1C', 1, 'SC', 3;
    'd2C', 1, 'SC', 4;
    'SC', 1, 'HC', 1;
    'split', 3, 'd1R', 1;
    'd1R', 1, 'd2R', 1;
    'split', 3, 'SR', 1;
    'd1R', 1, 'SR', 2;
    'd1R', 1, 'SR', 3;
    'd2R', 1, 'SR', 4;
    'SR', 1, 'HR', 1;
    'HL', 1, 'T', 1;
    'HC', 1, 'T', 2;
    'HC', 1, 'T', 3;
    'HR', 1, 'T', 4;
    'T', 1, 'heaveIdeal', 1;
    'HL', 1, 'fxL', 1;
    'heaveIdeal', 1, 'fxL', 2;
    'HC', 1, 'fxC', 1;
    'heaveIdeal', 1, 'fxC', 2;
    'HR', 1, 'fxR', 1;
    'heaveIdeal', 1, 'fxR', 2;
    'fxL', 1, 'flexQL', 1;
    'flexQL', 1, 'flexRL', 1;
    'fxC', 1, 'flexQC', 1;
    'flexQC', 1, 'flexRC', 1;
    'fxR', 1, 'flexQR', 1;
    'flexQR', 1, 'flexRR', 1;
    'heaveIdeal', 1, 'heaveQ', 1;
    'heaveQ', 1, 'heaveR', 1;
    'flexRL', 1, 'flexVec', 1;
    'flexRC', 1, 'flexVec', 2;
    'flexRR', 1, 'flexVec', 3;
    'flexVec', 1, 'flex', 1;
    'heaveR', 1, 'heave', 1;
    'bitsFlexC', 1, 'flexBits', 1;
    'bitsHeaveC', 1, 'heaveBits', 1;
};
for j = 1:size(wires, 1)
    add_line(name, sprintf('%s/%d', wires{j, 1}, wires{j, 2}), sprintf('%s/%d', wires{j, 3}, wires{j, 4}));
end
end
