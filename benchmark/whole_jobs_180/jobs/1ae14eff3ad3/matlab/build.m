function mdl = build()
%BUILD  Reversible stencil carriage calibration (memoryless, period 0.0625 s).
%   notch : fixdt(1,7,1), stored integer n, detent value n/2. Legal detents -6..6.
%   coil  : fixdt(1,11,5), stored word C, volts C/32.
%
%   Forward words for magnitude m = 0..6:  0 24 49 76 68 109 130
%   Detent d >= 0 : coil word = F(|d|)
%   Detent d <  0 : coil word = -F(|d|) - 5      (reverse preload of 5 counts)
%
%   Implemented as a 1-D lookup table over the 13 integer detents with
%   exact table reads at the integer detents (nearest read elsewhere): no arithmetic.

    mdl = 'reversible_stencil_carriage';
    if bdIsLoaded(mdl)
        close_system(mdl, 0);
    end
    new_system(mdl);
    set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
        'FixedStep', '0.0625', 'StopTime', '10');

    % --- detent table (integer detents -6..6) ---------------------------
    F    = [0 24 49 76 68 109 130];          % forward words, magnitude 0..6
    d    = -6:6;
    word = zeros(size(d));
    for k = 1:numel(d)
        m = abs(d(k));
        if d(k) >= 0
            word(k) = F(m + 1);
        else
            word(k) = -F(m + 1) - 5;
        end
    end
    volts = word / 32;                       % exact binary fractions (2^-5)

    % --- root inport -------------------------------------------------------
    inB = [mdl '/notch'];
    add_block('simulink/Sources/In1', inB, 'Position', [30 60 60 74]);
    set_param(inB, 'OutDataTypeStr', 'fixdt(1,7,1)', 'SignalType', 'real', ...
        'PortDimensions', '1', 'SampleTime', '0.0625', 'Interpolate', 'off');

    % --- memoryless table lookup ------------------------------------------
    ltB = [mdl '/detent_to_coil'];
    add_block('simulink/Lookup Tables/1-D Lookup Table', ltB, 'Position', [120 50 220 90]);
    set_param(ltB, 'NumberOfTableDimensions', '1', ...
        'BreakpointsForDimension1', mat2str(d), ...
        'Table', mat2str(volts), ...
        'InterpMethod', 'Nearest', ...
        'ExtrapMethod', 'Clip', ...
        'TableDataTypeStr', 'fixdt(1,11,5)', ...
        'OutDataTypeStr', 'fixdt(1,11,5)', ...
        'SampleTime', '-1');

    % --- root outport -------------------------------------------------------
    outB = [mdl '/coil'];
    add_block('simulink/Sinks/Out1', outB, 'Position', [280 60 310 74]);
    set_param(outB, 'OutDataTypeStr', 'fixdt(1,11,5)', 'SignalType', 'real', ...
        'PortDimensions', '1', 'SampleTime', '0.0625');

    add_line(mdl, 'notch/1', 'detent_to_coil/1');
    add_line(mdl, 'detent_to_coil/1', 'coil/1');
end
